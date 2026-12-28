# Ford/Mazda VCX Nano USB and J2534 04.04 — primary evidence

Web research only. No hardware, DLL loading, driver changes or vehicle I/O.

## Vehicle power documented; standalone USB validation unresolved

- [VXDIAG Ford/Mazda USB model, Product Parameters](https://vxdiag.com/products/usb-version-vxdiag-nano-for-ford-and-mazda): the vendor separately lists USB 2.0/1.1 as the wired port, J1962 as the diagnostic connector and vehicle supply as the power source (consumption below 1 W).
- [VXDIAG manual linked from that model, §3.1](https://vxdiag.com/pages/vxdiag-device-user-manual): setup includes both PC USB and vehicle OBD2 before checking the indicator and using VX Manager. The manual distinguishes driver management from diagnostics and lists PASSTHRU separately from brand drivers.

Neither establishes that USB alone can power the entire unit, nor rules out partial USB enumeration. With the vehicle connector disconnected, manager recognition, self-test and J2534 open/version success remain unconfirmed. Failure under USB alone would not isolate a DLL defect. Even a successful version query would not validate a vehicle channel or ECU response.

## Driver evidence and limits

- [SAE J2534/1_200412](https://saemobilus.sae.org/standards/j25341_200412-recommended-practice-pass-thru-vehicle-programming) identifies the December 2004 base publication. [SAE J2534-2_202012, Scope](https://saemobilus.sae.org/standards/j2534-2_202012-optional-pass-thru-features) explicitly ties optional extensions to API 04.04 and that December baseline. Optional features alone do not establish full conformance. The public abstracts are not the normative C header.
- [Quantex PassThruOpen, C and Windows examples](https://www.quantexlab.com/en/develop/j2534/pt_open.html): implementation evidence from another driver vendor. C returns long, accepts void* name (NULL in example) and unsigned long* output ID. Windows P/Invoke uses StdCall, signed 32-bit status, native pointer and out uint; Close takes the ID by value. The example names an x64 DLL, not a VXDIAG DLL.
- [Quantex PassThruReadVersion, Parameters and C example](https://www.quantexlab.com/en/develop/j2534/pt_readver.html): opened device ID by value, then separate writable char buffers in firmware, DLL, API order, each at least 80 bytes. A returned API string is distinct from the firmware and DLL versions.

No VXDIAG SDK header or installed binary was verified. Provider registration/path, bitness, exports, x86 calling convention, message packing and actual API result remain unverified for the target. Do not infer those from a generic J2534 product claim or another vendor’s examples.
