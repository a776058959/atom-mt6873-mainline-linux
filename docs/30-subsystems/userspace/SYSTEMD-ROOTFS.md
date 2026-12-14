# Read-only Arch rootfs systemd probe

## Goal

Validate systemd multi-user startup on the mainline kernel without changing
the `cust` filesystem or handing PID 1 to an untested root switch.

The existing Arch Linux ARM rootfs is on `/dev/sdc58` (`cust`), formatted as
ext4. Its normal `/sbin/init` link is incomplete, while
`/usr/lib/systemd/systemd` is present and executable.

## V88 design

V88 mounts `cust` as:

```text
ext4, ro, noload
```

It then creates a volatile overlay:

```text
lowerdir  /arch
upperdir  /overlay/upper
workdir   /overlay/work
merged    /newroot
```

The upper and work directories are on tmpfs. All systemd writes therefore
remain in RAM.

The diagnostic also:

- mounts proc, sysfs, devtmpfs, tmpfs and cgroup2 for systemd;
- masks the rootfs's raw persistent log units, p2-screen, network, sshd and
  serial getty units;
- adds a marker unit that writes `multi_user_reached=yes` to kmsg and creates
  `/run/atom-systemd-ready`;
- starts systemd as PID 1 of a new PID namespace through
  `unshare --pid --fork --mount-proc`;
- limits the test with a 90 second inner timeout and a 150 second kernel log
  watchdog;
- never switches the host initramfs away from its own PID 1.

The kernel config now explicitly enables overlayfs, cgroups, namespaces,
devtmpfs, tmpfs, fanotify, autofs and seccomp support required by this probe.

## Build and image

Build Mainline run `46234673880` succeeded with strict compiler
warning/error checks:

```text
Image.gz sha256    3aa98d51901ad2d4d4b18e9555a7d2234369bd30bd42ac44476c29b12a364466
DTB sha256         4c12019bf0bdb978655ecc4ccc160fcc8f39c5af462e25f368a32cd0d9264e06
initramfs sha256   ea20eaf2dd4550310cfba4414c4154926544787b85d28bcd7269bcc28c46cac2
V88 image sha256   d1b543ce4bd1e1d0b763bc2e606deffd7c938e0d980c665859eb4fc855a207c6
image size         22,554,624
```

The initramfs was repacked locally from the pinned Alpine base because a new
`workflow_dispatch` workflow does not become API-dispatched until it has been
registered from the repository's default branch. The reviewed
`build-systemd-rootfs.yml` remains in the feature branch for future use.

## Validation and flash

The V88 image passed all 79 structural checks. It was written only to
`recovery`; candidate-prefix readback matched the image hash.

```text
recovery before  e6e6da85beed00818983d6b606da4420378fdec7bd2bce9a11cffcf01d97e398
recovery after   620acc8317a37a5b869f236f1293f38f4d6a757ba04f9a8da32b7f1f5209f3c1
```

The after hash equals the locally calculated backup-plus-V88-prefix
expectation. A later manual recovery boot confirmed `cust_mount_rc=0`, then
failed with `overlayfs: failed to resolve '/overlay/upper': -2` and
`overlay_mount_rc=255`. The controlled panic ran and the device returned to
Android. Systemd was not started. The tmpfs mounted over the directory where
V88 had already created `upper` and `work`.

## V89 follow-up

V89 creates `upper` and `work` after mounting the tmpfs. It mounts proc for
the child PID namespace, provides a tmpfs `/dev` without the host block
nodes, and masks the Arch fstab in the overlay. The marker service alone
does not prove readiness: the probe also checks that systemd reports
`multi-user.target` active.

Only `/init` changed in the initramfs. The kernel and DTB from run
`46234673880` were reused; shell syntax, archive integrity and all 79 image
checks passed. V89 was written only to `recovery`, and the candidate-prefix
readback matched the image SHA-256. Flashing did not reboot the phone.

A later manual recovery boot confirmed `cust_mount_rc=0` and
`overlay_mount_rc=0`. Systemd 257 ran as PID 1 in the child namespace and
reached `basic.target`. The diagnostic marker service failed at
`EXEC` with `/bin/sh: No such file or directory` (`203/EXEC`); the
underlying path, symlink, or interpreter failure was not isolated.
The 75-second readiness wait expired without a marker or a logged
`multi-user.target` transition. The probe gated its target query on the
marker file, so this is not an independent check of the target state.
`console-getty.service` also hit its restart limit. The probe then forced
its expected panic, and the device returned to Android.

A subsequent read-only rootfs audit confirmed that `/bin/sh`, `systemctl`,
`mount` and several systemd helpers are missing. The observed `EXEC` failures
are therefore not evidence of a kernel defect. Distribution bring-up is
deferred until a complete rootfs is available; the current rootfs was not
modified. Kernel hardware support remains the priority.

## Not yet verified

- whether all systemd controllers required beyond `basic.target` work;
- whether systemd reaches `multi-user.target` independently of the marker;
- writes surviving a reboot;
- a real root switch with systemd as host PID 1;
- display-manager/Weston startup from the persistent rootfs;
- suspend/resume and reboot recovery.
