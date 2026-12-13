#!/bin/bash
# Windows Game Tools: wine wrapper for winetricks.
#
# Batocera 44's wine-tkg can't start a 64-bit built-in program by its full
# path ("wine C:\windows\regedit.exe" -> "failed to open", status 53) but can
# by its bare name ("wine regedit.exe"). Winetricks uses full paths, so most
# verbs failed in wine-tkg bottles. This turns C:\windows\<name>.exe and
# C:\windows\system32\<name>.exe into <name>.exe (both find the same 64-bit
# program) and runs the real wine, $WGT_REAL_WINE, with everything else as is.
real="${WGT_REAL_WINE:?WGT_REAL_WINE is not set}"
if [ $# -gt 0 ]; then
    case "${1,,}" in
        'c:\windows\'*.exe | 'c:\windows\system32\'*.exe)
            name="${1##*\\}"
            case "${name}" in *\\*|*/*) ;; *) shift; set -- "${name}" "$@" ;; esac
            ;;
    esac
fi
exec "${real}" "$@"
