"""Adds Open Arcade Loader to EmulationStation's systems, and takes it out.

    es_systems.py install <state file>
    es_systems.py remove <state file>

A system Batocera doesn't have goes into es_systems_openarcadeloader.cfg. One
that another es_systems_*.cfg already has only gets this emulator added there,
as a second choice. Lindbergh keeps Batocera's own loader as its default.
"""
import copy
import glob
import json
import os
import sys
import xml.etree.ElementTree as ET

EMULATOR = 'openarcadeloader'
STOCK = '/usr/share/emulationstation/es_systems.cfg'
ES_DIR = '/userdata/system/configs/emulationstation'
OWN = os.path.join(ES_DIR, 'es_systems_openarcadeloader.cfg')
ROMS = '/userdata/roms'
CONF = '/userdata/system/batocera.conf'
EXTENSIONS = ['.squashfs', '.windowsloader', '.linuxloader']
INFO = '''Games for Open Arcade Loader: a .squashfs image of the game's folder,
or the folder itself with its <gameid>.windowsloader (or .linuxloader) file.
https://github.com/openarcadeloader/openarcadeloader
'''

# Folder name (the same as in the RGS build): full name, manufacturer, year
SYSTEMS = {
    'adrenaline': ('Adrenaline Arcade', 'Adrenaline Amusements', '2010'),
    'arcadepc': ('Arcade PC', 'Arcade', '2000'),
    'exboard': ('eX-Board', 'Examu', '2008'),
    'globalvr': ('Global VR', 'Global VR', '2001'),
    'igspc': ('IGS PC', 'IGS', '2008'),
    'konamipc': ('Konami PC Based', 'Konami', '2004'),
    'namcoes3': ('Namco System ES3', 'Namco', '2013'),
    'nesicax': ('NESiCAxLive', 'Taito', '2010'),
    'nesicax2': ('NESiCAxLive2', 'Taito', '2017'),
    'rawthrills': ('Raw Thrills', 'Raw Thrills', '2001'),
    'segaalls': ('Sega ALLS', 'Sega', '2018'),
    'segaer': ('Sega Europa-R', 'Sega', '2008'),
    'seganu': ('Sega Nu', 'Sega', '2013'),
    'segare': ('Sega RingEdge', 'Sega', '2009'),
    'segarw': ('Sega RingWide', 'Sega', '2009'),
    'typex': ('Taito Type X', 'Taito', '2004'),
    'typex2': ('Taito Type X2', 'Taito', '2007'),
    'unis': ('UNIS Arcade Machines', 'UNIS Technology', '2005'),
    'wahlap': ('Wahlap Arcade Machines', 'Wahlap Technology', '2010'),
}
# Batocera's own systems that get this emulator as a second choice
SHARED = ['lindbergh']


def parse(path):
    return ET.parse(path, ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))


def write(tree, path):
    ET.indent(tree, space='  ')
    tree.write(path + '.tmp', encoding='UTF-8', xml_declaration=True)
    os.replace(path + '.tmp', path)


def find(root, name):
    return next((s for s in root.iter('system') if s.findtext('name') == name), None)


def add_emulator(system, default):
    emulators = system.find('emulators')
    if emulators is None:
        emulators = ET.SubElement(system, 'emulators')
    if any(e.get('name') == EMULATOR for e in emulators.findall('emulator')):
        return
    cores = ET.SubElement(ET.SubElement(emulators, 'emulator', name=EMULATOR), 'cores')
    ET.SubElement(cores, 'core', default='true' if default else 'false').text = EMULATOR


def other_files():
    """The other es_systems_*.cfg files (not a full es_systems.cfg replacement)."""
    for path in sorted(glob.glob(os.path.join(ES_DIR, 'es_systems_*.cfg'))):
        if path != OWN:
            try:
                yield path, parse(path)
            except (OSError, ET.ParseError) as e:
                print(f'Skipping {path}: {e}')


def new_system(name, stock):
    full, manufacturer, year = SYSTEMS[name]
    # Batocera's own command (its launcher depends on the version), with the
    # emulator given: Batocera has no default one for these systems
    command = next(s.findtext('command') for s in stock.iter('system')
                   if '%SYSTEM%' in (s.findtext('command') or '') and '%ROM%' in s.findtext('command'))
    if '%EMULATOR%' not in command:
        command = command.replace('-rom %ROM%', '-emulator %EMULATOR% -core %CORE% -rom %ROM%')
    system = ET.Element('system')
    for tag, text in (('fullname', full), ('name', name), ('manufacturer', manufacturer), ('release', year),
                      ('hardware', 'arcade'), ('path', f'{ROMS}/{name}'), ('extension', ' '.join(EXTENSIONS)),
                      ('command', command), ('platform', 'arcade'), ('theme', name)):
        ET.SubElement(system, tag).text = text
    add_emulator(system, True)
    return system


def set_defaults(names):
    """Batocera has no default emulator for systems it doesn't know, and 44 won't
    start a game without one, so it goes in batocera.conf (one the user chose stays)."""
    try:
        with open(CONF, encoding='latin1', newline='') as f:
            text = f.read()
    except FileNotFoundError:
        text = ''
    keys = {line.partition('=')[0].strip() for line in text.splitlines()}
    lines = [f'{name}.{key}={EMULATOR}\n' for name in names if f'{name}.emulator' not in keys
             for key in ('emulator', 'core')]
    if lines:
        with open(CONF, 'a', encoding='latin1', newline='') as f:
            f.write(('\n' if text and not text.endswith('\n') else '') + ''.join(lines))


def load_state(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def install(state_file):
    stock = ET.parse(STOCK).getroot()
    others = list(other_files())
    # Extensions added to other files' systems: {file: {system: [extensions]}}
    added = load_state(state_file).get('extensions', {})
    own = ET.Element('systemList')
    changed = {}
    created = []
    for name in [*SYSTEMS, *SHARED]:
        path, tree = next(((p, t) for p, t in others if find(t.getroot(), name) is not None), (None, None))
        if path:
            system = find(tree.getroot(), name)
            stock_system = find(stock, name)
            if system.find('emulators') is None and stock_system is not None \
                    and stock_system.find('emulators') is not None:
                system.append(copy.deepcopy(stock_system.find('emulators')))
            add_emulator(system, False)
            ext = system.find('extension')
            if ext is not None:
                missing = [e for e in EXTENSIONS if e not in (ext.text or '').split()]
                if missing:
                    ext.text = ' '.join((ext.text or '').split() + missing)
                    known = added.setdefault(path, {}).setdefault(name, [])
                    known += [e for e in missing if e not in known]
            changed[path] = tree
        elif (system := find(stock, name)) is not None:
            # Only the emulator list: ES takes the rest from Batocera's file
            entry = ET.SubElement(own, 'system')
            ET.SubElement(entry, 'name').text = name
            if system.find('emulators') is not None:
                entry.append(copy.deepcopy(system.find('emulators')))
            add_emulator(entry, False)
        elif name in SYSTEMS:
            own.append(new_system(name, stock))
            created.append(name)
        folder = f'{ROMS}/{name}'
        if not os.path.isdir(folder):
            os.makedirs(folder)
            with open(f'{folder}/_info.txt', 'w') as f:
                f.write(INFO)
    with open(state_file, 'w') as f:      # before the files, so a stop halfway can be undone
        json.dump({'extensions': added}, f)
    for path, tree in changed.items():
        write(tree, path)
        print(f'Added to {path}')
    write(ET.ElementTree(own), OWN)
    set_defaults(created)


def remove(state_file):
    added = load_state(state_file).get('extensions', {})
    if os.path.exists(OWN):
        os.remove(OWN)
    for path, tree in other_files():
        changed = False
        for system in tree.getroot().iter('system'):
            emulators = system.find('emulators')
            if emulators is None:
                continue
            for emulator in list(emulators.findall('emulator')):
                if emulator.get('name') == EMULATOR:
                    emulators.remove(emulator)
                    changed = True
            mine = added.get(path, {}).get(system.findtext('name'), [])
            ext = system.find('extension')
            if mine and ext is not None:
                ext.text = ' '.join(e for e in (ext.text or '').split() if e not in mine)
                changed = True
        if changed:
            write(tree, path)
    # The game folders this add-on made, if there is nothing in them
    for name in SYSTEMS:
        folder = f'{ROMS}/{name}'
        try:
            with open(f'{folder}/_info.txt') as f:
                ours = f.read() == INFO
            if ours and os.listdir(folder) == ['_info.txt']:
                os.remove(f'{folder}/_info.txt')
                os.rmdir(folder)
        except OSError:
            pass


if __name__ == '__main__':
    {'install': install, 'remove': remove}[sys.argv[1]](sys.argv[2])
