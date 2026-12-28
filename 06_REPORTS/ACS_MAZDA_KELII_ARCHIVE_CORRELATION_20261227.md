# ACS — Kelii recovered software correlation
Date: 2026-12-27 HST. Scope: read-only archive, existing project and vehicle mirror; no live diagnostic commands.

## Confirmed local findings
- August 4 Dell J2534 registry export lists ALLScanner VXDIAG under PassThruSupport.04.04, FunctionLibrary C:\ProgramData\VCX\Apps\PASSTHRU\VCXPT32.dll, ConfigApplication J2534Tool.exe, advertised CAN and ISO15765. This is historical registry evidence, not proof the DLL is available now, that it binds to this Nano, or that it supports full memory reads.
- Dell uninstall export registers VX Manager 1.9.1.0420 and VersaTuner Free 26.2.2.0. vxdiag.zip contains VX Manager 1.9.1.0420.exe. Both Free VersaTuner installers were located, no paid edition or original backup established. No installer was executed.
- TOAD customer ZIP contains TOAD-Scan-Customer-45698H.exe. Vendor describes additional membership software and Mazda diagnostic support; exact PCM image extraction is unproven for this package. Do not conflate TOAD Scan executable with all membership downloads.
- mazda.csv is an HP Tuners CSV Log File created 2025-11-27; 23 channels including fuel trims, engine speed, throttle, fuel pressure and module voltage. It contains no VIN in its Vehicle Information section and is not a firmware backup. mazda2012.hpl was located; contents not decoded.
- Recovered tune-extension search found HPT files whose names mostly describe GM/LS work; no Mazda-named tune file or VersaTuner saved backup found by that search. Names alone do not establish vehicle identity. Unidentified files, archives and alternative extensions remain unexamined.
- Kelii local mirrored ECU 7E8 record confirms VIN JM1BL1V7XC1631431, calibration PE2GEM000PE06020, CVN CDA08E85; F111 PE07-188K1-A, F112 PE2G-18881-M, F113 PE2G-18881-L, F188 PE2G-188K2-M. Physical supplier/processor/revision still unverified.
- Existing /home/kelii/j2534/backend-state.json reports backend none. Source shows Backend.request returns NO DATA; do not present this as a usable pass-through implementation.

## Vendor cross-check
- HP Tuners supported vehicles page (https://www.hptuners.com/vehicles/) Mazda section lists 2016–2023 MX-5 Miata 2.0 ND1/ND2, not the 2012 Mazda3. Existing Mazda data log does not establish VCM Editor support. HP Tuners read documentation concerns calibration data, not full chip coverage: https://support.hptuners.com/support/solutions/articles/153000104826-reading-a-vehicle .
- Total Car Diagnostics TOAD membership description: https://www.totalcardiagnostics.com/learn/what-is-toad/ ; Ford/Mazda support: https://www.totalcardiagnostics.com/support/Knowledgebase/Article/View/69/2/what-you-can-change-tune-or-modify-on-your-ford-vehicle . Neither establishes direct whole-image read for this exact PCM.

## Next actionable work
1. Check existing TOAD membership's actual included applications and official support without buying anything. Ask vendor for exact direct original-read coverage if needed, subject to owner approval of outgoing message.
2. Determine whether recovered VX Manager driver exists as an actual installed DLL in a legitimate Windows environment; verify the specific Nano and documented J2534 API offline before considering a supervised connection.
3. Obtain a VIN-specific service/parts cross-reference or unobstructed PCM label to establish physical controller variant; seek documented direct-read procedure, scope and integrity verification.
4. Do not issue ECU memory/programming requests or represent a diagnostic scan or calibration file as a full firmware image. No vehicle connection required for current checks.
5. Correlate findings with Cortana's existing `MAZDA_BACKUP_SCOPE.md`. No report was transmitted by this command.

## Source SHA-256
- e12c7043e0ea415a9aefe20ad9becd1e47896854f951061eb244b9fa72bdcea8 | 12466 bytes | `/mnt/mybook-recovery-1/paid-tree/Organized/Technology/Devices/Dell/Desktop/DiagnosticCleanupBackup-20260804/J2534-32bit.reg`
- b852571e709cb91049c3abd6508dc0aea7558e7f6c8505fe419f471536e9db10 | 92288 bytes | `/mnt/mybook-recovery-1/paid-tree/Organized/Technology/Devices/Dell/Desktop/DiagnosticCleanupBackup-20260804/Uninstall-32bit.reg`
- 312b497151aedd4c96b68b718d4903ff4aac2b16b3fe6a002c88958d2ac27aa1 | 70792020 bytes | `/mnt/mybook-recovery-1/paid-tree/Organized/Technology/Devices/Dell/Downloads/vxdiag.zip`
- 14fcf0b163a9df2ef11eb98c5748b2710eeed6cc3a8b1509dce85b081e294679 | 13726888 bytes | `/mnt/mybook-recovery-1/paid-tree/Organized/Technology/Devices/Dell/Downloads/VersaTunerFree-26.2.2.exe`
- ace9747debd61f1410ee0405532f78ef22ba3e8899aa414e3c102177aad9d51c | 13725280 bytes | `/mnt/mybook-recovery-1/paid-tree/Organized/Technology/Bulk_Storage/Installers/VersaTunerFree-25.2.1.exe`
- 0cd4d523b6090f5ec881c90f25dd3cede70d18a406ce943554c32b82265cf5c3 | 10200022 bytes | `/mnt/mybook-recovery-1/paid-tree/Organized/Business/Devices/Dell/Downloads/TOAD-Scan-Customer-45698H.zip`
- 43b546b3c060d0d91ae9b077aade11ae616efaebaf21f20d908d7e8e3c075bb2 | 223772 bytes | `/mnt/mybook-recovery-1/paid-tree/Organized/Personal/Devices/Dell/Downloads/mazda.csv`
- dad18cdc4ba6023ae0c93561dd784c5987475504a06f44d1c88facf6a4882782 | 33680 bytes | `/mnt/mybook-recovery-1/paid-tree/Organized/Miscellaneous/Devices/Dell/Downloads/mazda2012.hpl`
- d0ec66a750939c129d2d4dfd9b55b809cf76b95ef73d0cb6a2d722c5af0c50aa | 10881 bytes | `/home/kelii/acs-obd/vehicles/JM1BL1V7XC1631431/modules/7E8.json`
- d927d9fbe39cc56603a3932a8c94ab360ccc3c62c307511dc6bdc8e67ad8f6a1 | 76 bytes | `/home/kelii/j2534/backend-state.json`
- 3851a7984ec61658b960bc2f551f50c9fb885bae472b6280f81912c2b9e7757b | 4335 bytes | `/home/kelii/j2534/j2534_bridge.py`
