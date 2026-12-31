// SPDX-License-Identifier: GPL-2.0-only
/* One forwarding-hop compensation for explicitly selected tether links. */
#include <linux/init.h>
#include <linux/ip.h>
#include <linux/ipv6.h>
#include <linux/jump_label.h>
#include <linux/mutex.h>
#include <linux/netdevice.h>
#include <linux/rcupdate.h>
#include <linux/slab.h>
#include <linux/spinlock.h>
#include <linux/sysctl.h>
#include <net/checksum.h>
#include <net/ishtar_tether.h>
#include <net/net_namespace.h>
#include <net/sch_generic.h>

#define ISHTAR_MAX_IFACES 16
#define ISHTAR_CONFIG_SIZE 384

struct ishtar_tether_links {
	unsigned int down[ISHTAR_MAX_IFACES];
	unsigned int up[ISHTAR_MAX_IFACES];
};

static DEFINE_MUTEX(ishtar_config_mutex);
static DEFINE_RWLOCK(ishtar_links_lock);
static DEFINE_STATIC_KEY_FALSE(ishtar_tether_active);
static struct ishtar_tether_links ishtar_links;
static char ishtar_config[ISHTAR_CONFIG_SIZE] = ";";

static int ishtar_parse_links(char *text, unsigned int *links)
{
	char *part;
	unsigned int count = 0, value, i;

	if (!*text)
		return 0;
	while ((part = strsep(&text, ",")) != NULL) {
		if (count == ISHTAR_MAX_IFACES || !*part ||
		    kstrtouint(part, 10, &value) || !value || value > INT_MAX)
			return -EINVAL;
		for (i = 0; i < count; ++i)
			if (links[i] == value)
				return -EINVAL;
		links[count++] = value;
	}
	return 0;
}

static int ishtar_configure(struct ctl_table *table, int write, void *buffer,
			    size_t *lenp, loff_t *ppos)
{
	struct ishtar_tether_links next = {};
	char staged[ISHTAR_CONFIG_SIZE], parsed[ISHTAR_CONFIG_SIZE];
	struct ctl_table temporary = *table;
	char *up;
	int err;

	mutex_lock(&ishtar_config_mutex);
	if (!write) {
		err = proc_dostring(table, write, buffer, lenp, ppos);
		goto out;
	}
	/* Accept one complete update; never append a partial policy. */
	if (*ppos || !*lenp || *lenp >= sizeof(staged)) {
		err = -EINVAL;
		goto out;
	}
	strscpy(staged, ishtar_config, sizeof(staged));
	temporary.data = staged;
	err = proc_dostring(&temporary, write, buffer, lenp, ppos);
	if (err)
		goto out;
	strscpy(parsed, staged, sizeof(parsed));
	up = strchr(parsed, ';');
	if (!up || strchr(up + 1, ';')) {
		err = -EINVAL;
		goto out;
	}
	*up++ = '\0';
	err = ishtar_parse_links(parsed, next.down);
	if (!err)
		err = ishtar_parse_links(up, next.up);
	if (err)
		goto out;
	write_lock_bh(&ishtar_links_lock);
	ishtar_links = next;
	write_unlock_bh(&ishtar_links_lock);
	if (next.down[0] && next.up[0])
		static_branch_enable(&ishtar_tether_active);
	else
		static_branch_disable(&ishtar_tether_active);
	strscpy(ishtar_config, staged, sizeof(ishtar_config));
out:
	mutex_unlock(&ishtar_config_mutex);
	return err;
}

bool ishtar_tether_upstream(const struct net_device *in,
			    const struct net_device *out)
{
	unsigned int i;
	bool down = false, up = false;

	if (!static_branch_unlikely(&ishtar_tether_active))
		return false;
	if (!in || !out || in == out ||
	    !net_eq(dev_net(in), &init_net) ||
	    !net_eq(dev_net(out), &init_net))
		return false;
	read_lock_bh(&ishtar_links_lock);
	for (i = 0; i < ISHTAR_MAX_IFACES; ++i) {
		down |= ishtar_links.down[i] == in->ifindex;
		up |= ishtar_links.up[i] == out->ifindex;
	}
	read_unlock_bh(&ishtar_links_lock);
	return down && up;
}

/* Android's ingress TC program already decremented the forwarded header.
 * Its successful redirect bypasses ip_forward/ip6_forward. Compensate here
 * exactly once; the normal stack only uses the conditional decrement below.
 */
int ishtar_tether_bpf_compensate(struct sk_buff *skb, struct net_device *out)
{
	int offset = skb_network_offset(skb);
	struct iphdr *ip4;
	struct ipv6hdr *ip6;
	u8 ttl;

	if (!skb_at_tc_ingress(skb) || skb->sk ||
	    !ishtar_tether_upstream(skb->dev, out))
		return 0;
	if (offset < 0)
		return -EINVAL;
	if (skb->protocol == htons(ETH_P_IP)) {
		if (skb_ensure_writable(skb, offset + sizeof(*ip4)))
			return -ENOMEM;
		ip4 = ip_hdr(skb);
		if (ip4->version != 4 || ip4->ihl < 5 || !ip4->ttl)
			return -EINVAL;
		ttl = ip4->ttl == 255 ? 255 : ip4->ttl + 1;
		csum_replace2(&ip4->check, htons(ip4->ttl << 8), htons(ttl << 8));
		ip4->ttl = ttl;
	} else if (skb->protocol == htons(ETH_P_IPV6)) {
		if (skb_ensure_writable(skb, offset + sizeof(*ip6)))
			return -ENOMEM;
		ip6 = ipv6_hdr(skb);
		if (ip6->version != 6 || !ip6->hop_limit)
			return -EINVAL;
		if (ip6->hop_limit != 255) {
			ttl = ip6->hop_limit;
			ip6->hop_limit++;
			if (skb->ip_summed == CHECKSUM_COMPLETE)
				skb->csum = csum_add(skb->csum,
					csum_sub((__force __wsum)htons(ip6->hop_limit),
						 (__force __wsum)htons(ttl)));
		}
	}
	return 0;
}

static struct ctl_table ishtar_tether_table[] = {
	{
		.procname = "ishtar_tether_ttl",
		.data = ishtar_config,
		.maxlen = sizeof(ishtar_config),
		.mode = 0644,
		.proc_handler = ishtar_configure,
	},
	{}
};

static int ishtar_device_event(struct notifier_block *block, unsigned long event,
			       void *data)
{
	struct net_device *dev = netdev_notifier_info_to_dev(data);
	unsigned int i;

	if (event != NETDEV_UNREGISTER && event != NETDEV_DOWN)
		return NOTIFY_DONE;
	if (!net_eq(dev_net(dev), &init_net))
		return NOTIFY_DONE;
	write_lock_bh(&ishtar_links_lock);
	for (i = 0; i < ISHTAR_MAX_IFACES; ++i) {
		if (ishtar_links.down[i] == dev->ifindex)
			ishtar_links.down[i] = 0;
		if (ishtar_links.up[i] == dev->ifindex)
			ishtar_links.up[i] = 0;
	}
	write_unlock_bh(&ishtar_links_lock);
	return NOTIFY_DONE;
}

static struct notifier_block ishtar_device_notifier = {
	.notifier_call = ishtar_device_event,
};

static int __init ishtar_tether_init(void)
{
	int err = register_netdevice_notifier(&ishtar_device_notifier);

	if (err)
		return err;
	/* netd requires an interface name. lo is permanent in init_net;
	 * packet selection still uses only the configured interface indices.
	 */
	return register_net_sysctl(&init_net, "net/ipv4/conf/lo",
				   ishtar_tether_table) ? 0 : -ENOMEM;
}
late_initcall(ishtar_tether_init);
