"""Stream the signed image set into a stored ZIP64, including a validated recovery map."""
import hashlib
import json
import struct
import sys
import zipfile
import zlib
from pathlib import Path
from color import BASE
from superimg import MIB, SUPER, Original, layout, validate, zip_offset, copy_range
from sign import SYSTEM,HARDWARE,XIAOMI
from update import TARGETS, digest

ROOT = Path(__file__).resolve().parent
NAMES = {'cn':'ColorOS17_PMA120_17.0.2.300_CN_GMS_R8', 'gl':'ColorOS17_CPH2841_17.0.2.300_EX01_VN_R8',
         'mi':'HyperOS4_OS4.0.2.0.XMACNXM_CN_GMS'}
REC = 'META-INF/com/google/android/update-binary'
RESERVE = 16384


def info(name):
    i = zipfile.ZipInfo(name,(2026,12,23,0,0,0))
    i.external_attr = (0o100755 if name == REC or name.endswith(('.sh','.py')) else 0o100644) << 16
    return i


def recovery(title, spec, length):
    lines = ['    process %s %d %d %s' % (part,row['offset'],row['size'],row['sha256'])
             for part,row in spec.items()]
    data = (ROOT/'update-binary.in').read_text().replace('@TITLE@',title).replace(
        '@LENGTH@',str(length)).replace('@TABLE@','\n'.join(lines)).encode()
    if len(data) >= RESERVE:
        raise ValueError('Recovery map too long')
    return data.ljust(RESERVE-1,b' ')+b'\n'


def write_super(dst, signed, mi, checksum):
    parts = SYSTEM + HARDWARE + (XIAOMI if mi else ())
    files = {key:signed/(key+'.img') for key in parts}
    head = layout(Original(Path(BASE['cn'])).head,{k:v.stat().st_size for k,v in files.items()})
    def emit(data):
        dst.write(data)
        checksum.update(data)
    emit(head)
    pos = len(head)
    for name,(offset,size) in validate(head).items():
        emit(bytes(offset-pos))
        with files[name].open('rb') as src:
            copy_range(src,dst,size,checksum)
        pos = offset+size
    while pos < SUPER:
        n = min(SUPER-pos,4*MIB)
        emit(bytes(n))
        pos += n


def instructions(region):
    base = 'OS4.0.2.0.XMACNXM' if region == 'mi' else 'OS3.0.308.0.WMACNXM (original port firmware)'
    if region == 'cn':
        guidance = ('This CN package writes the full super partition. It replaces both logical slots.\n'
                    'Use the host updater for this build. Do not use Global Skyward V4 or sideload this ZIP.\n'
                    'The CN partition layout differs from Global. Stock recovery is unsupported.\n')
    elif region == 'gl':
        guidance = ('This host package replaces the full super partition. Global Skyward V4 is a separate ZIP.\n'
                    'It requires a matching slot A layout and will refuse active slot B mappings.\n'
                    'Never install over another live system. Stock recovery is unsupported.\n')
    else:
        guidance = 'Use the host updater with this full super package. Stock recovery is unsupported.\n'
    message = f'''{NAMES[region]} for Xiaomi 13 Ultra (ishtar)
Experimental development image. Requires an unlocked ishtar with matching {base} firmware.
Do not relock the bootloader with development images installed. Keep a known good stock restore package.
Back up everything first. Both logical slots are replaced. There is no B system to fall back to.
Do not install during a pending update or snapshot merge. Switching OS families can require a separate
factory reset and may make existing encrypted data inaccessible. No automatic format, reboot or root.
The installers leave firmware, physical slot B, recovery, misc, metadata and userdata alone.

Verify the ZIP SHA-256 from the separate checksum file. Extract to an ordinary filesystem supporting
files over 9 GiB. On Windows, Linux or macOS, use Python 3.10+ and Android platform-tools on PATH.
Run python3 update.py for offline file verification. For a deliberate installation use bootloader
fastboot and python3 update.py --flash SERIAL, substituting the serial from fastboot devices.
Run python3 update.py --check SERIAL for read-only bootloader checks. Both fastboot modes require
bootloader support for the snapshot status and slot variables. Fastboot does not verify readback.
{guidance}If an installer fails after writing, remain in recovery or fastboot for diagnosis.
'''
    if region == 'mi':
        message += 'The optional directory contains the original Mi Shop APK, moved out of product to fit GMS.\n'
    else:
        message += ('Includes Xiaomi-signed ishtar Camera 6.7.000710.0 as a privileged system app.\n'
                    'Older ports used a different camera signer. Use a clean install when switching.\n'
                    'The language for new users is English.\n')
        if region == 'gl':
            message += ('R8 binds the on-screen optical engine to system_server for fingerprint\n'
                        'enrollment and authentication, using the vendor extension grant it already\n'
                        'holds. Android keeps the overlay, physical-touch checks, cancellation and\n'
                        'cleanup for keyguard and app prompts.\n'
                        'R7 prevents the false 80% charging prompt when the OPPO alert source is absent.\n'
                        'Retains the power key, media, display, signal and SMS wake-lock fixes.\n'
                        'Uses Android carrier names, the system call waveform and read-only MiCharge.\n'
                        'The first boot rebuilds the Android runtime image. Allow extra time.\n'
                        'Display defaults to the native ishtar density. The boot scripts leave user zoom alone.\n'
                        'Default region is Vietnam (en-VN) on the CPH2841 EX01 Malaysia donor.\n'
                        'Includes the OPlus-signed dual-ABI runtime for the Xiaomi ARM32 OMX service.\n'
                        'Keep the bootloader unlocked. This is a development build.\n')
        else:
            message += ('PMA120 CN R8 uses English (Vietnam) for new users and keeps the China service region.\n'
                        'It retains the CN dual-ABI runtime, GMS, Android Auto and Circle to Search integration.\n'
                        'It keeps the R7 display, key, media, carrier, ringtone, SMS and charging alert fixes.\n'
                        'CN ships the unchanged R7 system framework, without the Global fingerprint engine.\n'
                        'Runtime images rebuild on first boot. Startup leaves user settings alone.\n'
                        'Verified offline only. CN has not been tested on the phone.\n')
    return message


def build(stage, region, output):
    work = stage/region
    signed = work/'signed'
    output.mkdir(exist_ok=True)
    final = output/(NAMES[region]+'_ishtar_TEST.zip')
    tmp = final.with_suffix('.zip.partial')
    if any(p.exists() or p.is_symlink() for p in (tmp,final,final.with_suffix('.zip.sha256'))):
        raise FileExistsError(final)
    spec = {}
    with zipfile.ZipFile(tmp,'w',allowZip64=True) as z:
        z.writestr(info(REC),bytes(RESERVE))
        z.writestr(info(REC.rsplit('/',1)[0]+'/updater-script'),b'# stub\n')
        z.writestr(info('README.txt'),instructions(region))
        z.writestr(info('update.py'),(ROOT/'update.py').read_bytes())
        z.writestr(info('2_UPDATE_KEEP_DATA.sh'),b'#!/bin/sh\nexec python3 "$(dirname "$0")/update.py" "$@"\n')
        z.writestr(info('2_UPDATE_KEEP_DATA.bat'),b'@echo off\r\npy -3 "%~dp0update.py" %*\r\nexit /b %errorlevel%\r\n')
        z.writestr(info('ishtar.avbpubkey'),(signed/'ishtar.avbpubkey').read_bytes())
        if region == 'mi':
            for f in sorted((work/'optional').glob('*.apk')):
                z.writestr(info('optional/'+f.name),f.read_bytes())
        else:
            z.writestr(info('camera_check.py'),(ROOT/'camera_check.py').read_bytes())
        for target in TARGETS:
            file = target.removesuffix('_a')+'.img'
            i = info('images/'+file)
            h = hashlib.sha256()
            with z.open(i,'w',force_zip64=target=='super') as dst:
                offset = z.fp.tell()
                if target == 'super':
                    write_super(dst,signed,region=='mi',h)
                else:
                    with (signed/file).open('rb') as src:
                        copy_range(src,dst,(signed/file).stat().st_size,h)
            spec[target] = {'offset':offset, 'size':i.file_size, 'sha256':h.hexdigest()}
            print(region,target,i.file_size,h.hexdigest(),flush=True)
        z.writestr(info('manifest.json'),json.dumps({'device':'ishtar','title':NAMES[region],'images':spec},indent=2))
    # Only the fixed-length installer and its two CRC fields are finalized.
    # ZipFile append mode regenerates the central directory from updated records.
    with zipfile.ZipFile(tmp,'a',allowZip64=True) as z:
        script = recovery(NAMES[region],spec,tmp.stat().st_size)
        i = z.getinfo(REC)
        i.CRC = zlib.crc32(script)
        z.fp.seek(i.header_offset+14)
        z.fp.write(struct.pack('<I',i.CRC))
        z.fp.seek(zip_offset(z,REC))
        z.fp.write(script)
        z.comment = b''
    audit(tmp,region)
    with zipfile.ZipFile(tmp) as z:
        with (work/'manifest.json').open('xb') as manifest:
            manifest.write(z.read('manifest.json'))
    checksum = digest(tmp)
    tmp.replace(final)
    final.with_suffix('.zip.sha256').write_text(checksum+'  '+final.name+'\n')
    print('Verified',final,checksum,flush=True)


def audit(file, region):
    with zipfile.ZipFile(file) as z:
        if len(set(z.namelist())) != len(z.namelist()):
            raise ValueError('Duplicate ZIP member')
        manifest = json.loads(z.read('manifest.json'))
        spec = manifest['images']
        if (manifest.get('device') != 'ishtar' or manifest.get('title') != NAMES[region] or
                tuple(spec) != TARGETS or z.read(REC) != recovery(NAMES[region],spec,file.stat().st_size)):
            raise ValueError('Installer metadata')
        for part,row in spec.items():
            path = 'images/'+part.removesuffix('_a')+'.img'
            if zip_offset(z,path) != row['offset'] or z.getinfo(path).file_size != row['size']:
                raise ValueError('Invalid image offset '+path)
        z.fp.seek(spec['super']['offset'])
        parts = validate(z.fp.read(MIB))
        if tuple(parts) != SYSTEM + HARDWARE + (XIAOMI if region == 'mi' else ()):
            raise ValueError('Unexpected super contents')
        for i in z.infolist():
            h = hashlib.sha256()
            with z.open(i) as src:
                for data in iter(lambda:src.read(4*MIB),b''):
                    h.update(data)
            if i.filename.startswith('images/'):
                name = Path(i.filename).stem
                if h.hexdigest() != spec[name if name == 'super' else name+'_a']['sha256']:
                    raise ValueError('Hash mismatch '+i.filename)


if __name__ == '__main__':
    build(Path(sys.argv[2]),sys.argv[1],Path('patched'))
