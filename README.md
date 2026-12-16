# POCO Dual

Experimental dual-boot research for the POCO X4 Pro 5G (veux, SM6375). The aim is to preserve HyperOS while investigating a separate iOS environment.

**Status 0.5 · Offline research only.** No working dual boot, device-tested kernel or installer is available. The upstream installation procedure erases Android user data. Do not flash these experiments.

## Local verification

Run `python3 -m unittest -v` from the repository root. These tests use fictional disk layouts. The macOS compile check requires a manual Actions run.

## Development notes

Read-only feasibility audit for POCO X4 Pro 5G 2201116PG, veux, SM6375. Target iOS 16.7.16 build 20H392. Android was observed on slot B with a locked bootloader. Preserve Android and user files.

[Reviewed snapshot](https://github.com/NMattyy/IOS-veux/tree/d5171b400c4a0c0adcdb644a5712d0582ea95304)

Run python3 audit.py /path/to/IOS-veux with an extracted source tree. Compare with evidence.json. Null means missing file and an empty list means no exact match. The audit reports line numbers only and always holds deployment. It cannot certify compatibility. Optional sh touch.sh prints accessible input names in Termux. A missing or generic name leaves the touch controller unknown.

The upstream README targets SG and SR. Its documented installation destroys userdata and replaces boot B. Kernel storage selection is configurable. Log writes follow the chosen volume but the host reader assumes userdata. Review the root builder, log reservation, installer and Android update behavior together. No separate volume or boot picker has been verified. No firmware, installation commands or device modifications are included.

## وضعیت
نصب متوقف است. پارتیشن مستقل تأیید نشده و فضای آزاد داخل اندروید، پارتیشن جداگانه نیست. وجود کد دو کنترلر لمس به معنی آزمایش موفق هر دو روی مدل پوکو نیست. مرحله بعدی شناسایی کنترلر و بررسی راه‌اندازی بدون تغییر اطلاعات گوشی است.

## 0.2 · Offline source experiment

The CIT display string matches the Samsung K6S 38 0C 0A reference in 0013-display.patch. The TP string K6S 38 32 0A does not establish a touch chip ID. Device identifiers are omitted.

From this directory run python3 check.py /path/to/xnu/patches/0008-storage-and-firmware.patch against the pinned snapshot. With the same argument readonly.py creates a separate review-only.patch and refuses overwrite. Python 3 and Git required. No upstream binaries or phone access required.

The review variant fixes the UFS root lookup to a hypothetical ioslab label and disables writes and persistent logs in this driver. Missing labels should stop lookup. No such partition has been established. A label does not guarantee isolation. The installer, boot shim and other drivers are outside this check. The upstream installer remains destructive. No firmware is included. A writable root is normally required for iOS. Do not deploy this experiment.

آزمایش فقط روی متن سورس انجام شده است. این ابزار پارتیشن نمی‌سازد و روی گوشی اجرا نشده است. نام فرضی ioslab روی گوشی تأیید نشده و نصب نسخه اصلی همچنان اطلاعات اندروید را پاک می‌کند.

## 0.3 · Offline layout and selection tests

Run python3 -m unittest -v in the extracted directory. Test ranges are fictional inclusive block numbers. No device is opened. This model checks a proposed map for overlaps and capacity. It cannot determine whether an existing partition was resized, validate an actual GPT or guarantee preservation of data. A free-space figure from Android is not a partition map.

At the pinned revision, 0008-storage-and-firmware.patch lines 1248–1260 return the first matching partition. Lines 1664–1665 and 1728 reserve a log ring at the end of the selected volume when enabled. The model conservatively leaves 1025 blocks at 4096 bytes each for future writable experiments. The previous review variant still disables writes.

The selector returns strings only. Android is the modeled default after a timeout, missing volume or previous failed trial. Nothing persists across reboots. No physical dual boot, slot edits, firmware or installer are included.

وضعیت گوشی واقعی همچنان نامشخص است. در این مرحله فقط نقشه‌های ساختگی بررسی شده‌اند. اعداد آزمون برای استفاده روی گوشی معتبر نیستند. به دلیل نبود نقشه واقعی و تأیید مستقل بودن فضای ذخیره‌سازی، نصب روی گوشی انجام نشده است.

## 0.4 · Build checks

Run sh compile-check.sh /path/to/IOS-veux with Debian cross GCC 14, libgcc ARM64 cross headers and AArch64 binutils. The script compiles seven upstream shim units in temporary storage, checks C object relocations, links an ELF, checks unresolved symbols, prints a digest and removes temporary output. See build-report.txt and repeat.txt. The separate host_test.c console test renders a synthetic panic screen in memory. It does not exercise the phone.

The Apple xnu-8796.141.3 archive was staged with BearSSL, libpthread and HFS from the pinned upstream commits, using the Python staging sections of the three upstream scripts. All 21 original patches applied sequentially with git apply. Then 0008 was reversed and replaced by the review variant. In bsd/dev/veux_ufs.c lines 668 and 728 confirmed the lab label and disabled writes. This change is in XNU only. It does not protect the shim or the upstream installer.

Linux make dry run reported missing /usr/bin/xcrun. The project's macOS/Xcode kernel build has not run. No device tree was supplied, no boot image was generated and no phone was tested.

بررسی ساخت واسط بوت موفق بود. فایل‌های این بسته برای بررسی آفلاین هستند. کرنل کامل و منوی انتخاب سیستم‌عامل هنوز آماده نیستند.

## 0.5 · Manual macOS build check

The workflow is .github/workflows/veux.yml. Preserve the hidden .github directory when importing into a dedicated repository. Run VEUX kernel compile check from Actions on the default branch. Review GitHub billing before triggering a macOS run. It has read-only repository access, no push trigger and a 120 minute timeout. It uploads only the build log and digest for three days. Treat logs as private.

prepare.py takes the pinned port checkout and a disposable builder checkout. It changes the builder in place. The source pin, builder pin and kernel target are in the workflow. The review-only storage change is mandatory. A failed numbered patch stops the builder. Eight generic patches already in the builder retain upstream warning behavior.

Local checks passed on Linux using both source snapshots, Bash syntax checking, 13 layout tests and 9 patch tests. actionlint 1.7.7 was run with macos-15-intel explicitly recognized from GitHub’s runner inventory and ShellCheck disabled. The macOS job has not run. The builder originally targeted Xcode 15. Compatibility with the runner's default Xcode remains unverified.

این نسخه فقط برای آزمون ساخت است. خروجی آن گزارش و اثرانگشت فایل کرنل است. هیچ فایل قابل فلش تولید یا منتشر نشده است.
