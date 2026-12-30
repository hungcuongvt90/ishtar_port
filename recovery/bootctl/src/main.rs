//! Recovery-only bootctl subset. Uses the same boot HAL as Skyward's slot screen.
use anyhow::{Context, Result, bail, ensure};
use skyward_binder::driver::Binder;
use skyward_vab::{SnapshotState, boot::BootControl};

fn main() -> Result<()> {
    let args = std::env::args().skip(1).collect::<Vec<_>>();
    let cmd = args.first().context("missing command")?.as_str();
    let running = skyward_vab::current_slot()?.context("missing booted slot")?;
    let (binder, hardware) = (Binder::open()?, Binder::hardware()?);
    let control = BootControl::open(&binder, &hardware)?;
    match (cmd, args.len()) {
        ("get-current-slot", 1) => println!("{}", running.number()),
        ("get-active-boot-slot", 1) => println!("{}", control.slots()?.active.number()),
        ("set-active-boot-slot", 2) => {
            let target = running.other();
            ensure!(
                args[1] == target.number().to_string(),
                "expected the opposite slot"
            );
            ensure!(
                skyward_vab::snapshot_state()? == SnapshotState::None,
                "pending update"
            );
            let state = control.slots()?;
            if state.active != target || !state.bootable[target.number() as usize] {
                control.set_active(target)?;
            }
            let state = control.slots()?;
            ensure!(
                state.active == target && state.bootable[target.number() as usize],
                "slot {} was not marked active and bootable",
                target.letter()
            );
        }
        _ => bail!("unexpected bootctl command"),
    }
    Ok(())
}
