/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _NET_ISHTAR_TETHER_H
#define _NET_ISHTAR_TETHER_H

#include <linux/types.h>

struct net_device;
struct sk_buff;

bool ishtar_tether_upstream(const struct net_device *in,
			    const struct net_device *out);
int ishtar_tether_bpf_compensate(struct sk_buff *skb, struct net_device *out);

#endif
