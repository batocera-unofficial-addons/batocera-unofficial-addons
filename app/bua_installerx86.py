#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import sys

# Validate before importing GUI dependencies or performing startup work.
def require_batocera():
    markers = (
        "/usr/share/batocera/batocera.version",
        "/usr/share/batocera/batocera.arch",
    )
    utilities = (
        "/usr/bin/batocera-settings-get",
        "/usr/bin/batocera-save-overlay",
    )
    try:
        supported = (
            all(os.path.isfile(path) and os.path.getsize(path) > 0 for path in markers)
            and all(os.path.isfile(path) and os.access(path, os.X_OK) for path in utilities)
        )
    except OSError:
        supported = False
    if not supported:
        sys.exit("ERROR: BUA is only supported on Batocera Linux.")


if __name__ == "__main__":
    require_batocera()

import threading
import subprocess
import signal
import pygame
import json
import math
import base64
import io
import re
import pty
import fcntl
import termios
from datetime import datetime, timezone
from urllib.parse import urlparse
import urllib.error
import urllib.request
import urllib.parse
import time
from typing import Dict, List, Tuple
import hashlib
import atexit
import shutil

# ------------------------------
# Live Update Block
# ------------------------------
# This code runs on EVERY launch before the main app loads.
# Use this for one-time setup tasks, migrations, or live fixes.
# Keep it lightweight - heavy operations will slow down app startup.

def live_update_block():
    """
    Code block that runs on every app launch.

    Use cases:
    - Install/update system services (like custom_service_handler)
    - Perform migrations or one-time fixes
    - Update configuration files
    - Check/install dependencies

    IMPORTANT: Keep this fast! It runs on EVERY launch.
    """
    try:
        setup_custom_service_handler()
        setup_window_rules()
        check_symlink_manager_and_warn()
        live_update()

    except Exception as e:
        print(f"[BUA] Live update block error: {e}")

# ------------------------------
# Translation System
# ------------------------------

# Translation cache
TRANSLATIONS: Dict[str, Dict[str, str]] = {}
CURRENT_LANGUAGE = "en"
LANGUAGE_FILE = "/userdata/system/add-ons/bua_language.txt"
RESOLUTION_FILE = "/userdata/system/add-ons/bua_resolution.txt"
CARDS_PER_PAGE_FILE = "/userdata/system/add-ons/bua_cards_per_page.txt"
CHANGELOG_HASH_FILE = "/userdata/system/add-ons/bua_changelog_hash.txt"
TRANSLATION_CACHE_FILE = "/userdata/system/add-ons/bua_translation_cache.json"
SPLASH_CACHE_FILE = "/userdata/system/add-ons/bua_splash.mp4"

# Default and current cards per page setting
DEFAULT_CARDS_PER_PAGE = "auto"  # "auto" or a number like "3", "5", "7", etc.
CARDS_PER_PAGE = DEFAULT_CARDS_PER_PAGE

# Cache for available languages (to avoid checking GitHub every time)
AVAILABLE_LANGUAGES_CACHE: List[Tuple[str, str, str]] = []
LANGUAGES_CACHE_CHECKED = False

# Directories to search for translation files (local fallback)
TRANSLATION_DIRS = [
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "translations", "Verified"),
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "translations"),
    "/userdata/system/add-ons/translations/Verified",
    "/userdata/system/add-ons/translations",
    "translations/Verified",
    "translations",
]

# GitHub URL for translations
TRANSLATION_BASE_URL = "https://raw.githubusercontent.com/batocera-unofficial-addons/batocera-unofficial-addons/main/app/translation"

class _IPv4HTTPSHandler(urllib.request.HTTPSHandler):
    """https over IPv4 only: an IPv6 address can't be reached from an IPv4
    source address, so the connection goes on to the IPv4 ones."""

    def https_open(self, req):
        import http.client

        def connection(host, **kwargs):
            return http.client.HTTPSConnection(host, source_address=("0.0.0.0", 0), **kwargs)
        return self.do_open(connection, req)


def _open_ipv4(request, timeout: float):
    return urllib.request.build_opener(_IPv4HTTPSHandler()).open(request, timeout=timeout)


def fetch_url_with_retry(url: str, headers: dict, timeout: int = 5, retries: int = 2) -> bytes:
    """
    Fetch URL with exponential backoff retry logic.
    The last retry uses IPv4: on some home networks GitHub drops many IPv6
    connections. Returns the response bytes or raises an exception after all
    retries fail.
    Set retries=0 for a single attempt with no error logging (useful for silent fallbacks).
    """
    import time
    import urllib.error
    last_error = None
    silent_mode = (retries == 0)  # Silent mode when no retries requested

    for attempt in range(retries + 1):
        try:
            if attempt > 0:
                wait_time = (2 ** attempt)  # Exponential backoff: 2s, 4s
                print(f"[BUA] Retry {attempt}/{retries} after {wait_time}s...")
                time.sleep(wait_time)

            req = urllib.request.Request(url, headers=headers)
            open_url = _open_ipv4 if retries and attempt == retries else urllib.request.urlopen
            with open_url(req, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as e:
            last_error = e
            if attempt < retries and not silent_mode:
                print(f"[BUA] HTTP Error {e.code}: {e.reason} - {url}")
            continue
        except urllib.error.URLError as e:
            last_error = e
            if attempt < retries and not silent_mode:
                print(f"[BUA] Network error: {e.reason} - {url}")
            continue
        except Exception as e:
            last_error = e
            if attempt < retries and not silent_mode:
                print(f"[BUA] Error: {e} - {url}")
            continue

    # All retries failed
    if not silent_mode:
        print(f"[BUA] Failed to fetch after {retries + 1} attempts: {url}")
    raise last_error

def load_translation_cache() -> Dict[str, Dict[str, str]]:
    """Load all cached translations from disk"""
    try:
        if os.path.exists(TRANSLATION_CACHE_FILE):
            with open(TRANSLATION_CACHE_FILE, 'r', encoding='utf-8') as f:
                cache = json.load(f)
                print(f"[BUA] Loaded translation cache with {len(cache)} languages")
                return cache
    except Exception as e:
        print(f"[BUA] Could not load translation cache: {e}")
    return {}

def save_translation_cache(cache: Dict[str, Dict[str, str]]):
    """Save all translations to disk cache"""
    try:
        os.makedirs(os.path.dirname(TRANSLATION_CACHE_FILE), exist_ok=True)
        with open(TRANSLATION_CACHE_FILE, 'w', encoding='utf-8') as f:
            json.dump(cache, f, ensure_ascii=False)
        print(f"[BUA] Saved translation cache with {len(cache)} languages")
    except Exception as e:
        print(f"[BUA] Could not save translation cache: {e}")

def load_translation_file(lang_code: str) -> Dict[str, str]:
    """Load a translation JSON file from GitHub, falling back to the disk cache"""
    cache = load_translation_cache()

    # Always try GitHub first, so strings added since the last run show up.
    # With a cached copy to fall back on, try once, so a slow network
    # doesn't hold up the start.
    try:
        github_url = f"{TRANSLATION_BASE_URL}/{lang_code}.json"
        print(f"[BUA] Downloading translation from: {github_url}")

        data_bytes = fetch_url_with_retry(
            github_url,
            headers={"User-Agent": "BUA-Installer"},
            timeout=5,
            retries=0 if lang_code in cache else 2
        )

        data = json.loads(data_bytes.decode('utf-8'))
        print(f"[BUA] Successfully downloaded translation {lang_code} ({len(data)} keys)")

        # Save to cache
        if cache.get(lang_code) != data:
            cache[lang_code] = data
            save_translation_cache(cache)

        return data
    except Exception as e:
        if lang_code in cache:
            print(f"[BUA] Could not download translation {lang_code} ({e}), using cached copy ({len(cache[lang_code])} keys)")
            return cache[lang_code]
        print(f"[BUA] ERROR: Could not load translation {lang_code} after retries: {e}")
        print(f"[BUA] Continuing with empty translation (English fallback)")
        return {}

def get_batocera_language() -> str:
    """Read system language from batocera.conf"""
    batocera_conf = "/userdata/system/batocera.conf"
    if os.path.exists(batocera_conf):
        try:
            with open(batocera_conf, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line.startswith('system.language='):
                        # Extract language code (e.g., "en_US" -> "en")
                        lang_value = line.split('=', 1)[1].strip()
                        # Map batocera locale codes to our language codes
                        if lang_value.startswith('en_'):
                            return 'en'
                        elif lang_value.startswith('es_'):
                            return 'es'
                        elif lang_value.startswith('fr_'):
                            return 'fr'
                        elif lang_value.startswith('de_'):
                            return 'de'
                        elif lang_value.startswith('it_'):
                            return 'it'
                        elif lang_value.startswith('pt_BR'):
                            return 'pt_BR'
                        elif lang_value.startswith('pt_'):
                            return 'pt'
                        elif lang_value.startswith('ru_'):
                            return 'ru'
                        elif lang_value.startswith('ja_'):
                            return 'ja'
                        elif lang_value.startswith('zh_CN'):
                            return 'zh'
                        elif lang_value.startswith('zh_TW'):
                            return 'zh_TW'
                        elif lang_value.startswith('ko_'):
                            return 'ko'
                        elif lang_value.startswith('ar_'):
                            return 'ar'
                        elif lang_value.startswith('nl_'):
                            return 'nl'
                        elif lang_value.startswith('pl_'):
                            return 'pl'
                        elif lang_value.startswith('tr_'):
                            return 'tr'
                        elif lang_value.startswith('vi_'):
                            return 'vi'
                        elif lang_value.startswith('th_'):
                            return 'th'
                        elif lang_value.startswith('sv_'):
                            return 'sv'
                        elif lang_value.startswith('no_'):
                            return 'no'
                        elif lang_value.startswith('da_'):
                            return 'da'
                        elif lang_value.startswith('fi_'):
                            return 'fi'
                        elif lang_value.startswith('cs_'):
                            return 'cs'
                        elif lang_value.startswith('hu_'):
                            return 'hu'
                        elif lang_value.startswith('ro_'):
                            return 'ro'
                        elif lang_value.startswith('uk_'):
                            return 'uk'
                        elif lang_value.startswith('el_'):
                            return 'el'
                        elif lang_value.startswith('he_'):
                            return 'he'
                        elif lang_value.startswith('hi_'):
                            return 'hi'
                        elif lang_value.startswith('id_'):
                            return 'id'
                        elif lang_value.startswith('ms_'):
                            return 'ms'
        except Exception as e:
            print(f"Error reading batocera.conf: {e}")
    return "en"

def load_language():
    """Load saved language preference"""
    global CURRENT_LANGUAGE, TRANSLATIONS

    # Priority 1: Check if user has manually set a language in BUA
    user_set_language = False
    try:
        if os.path.exists(LANGUAGE_FILE):
            with open(LANGUAGE_FILE, 'r') as f:
                lang = f.read().strip()
                if lang:
                    CURRENT_LANGUAGE = lang
                    user_set_language = True
    except Exception:
        pass

    # Priority 2: If no user preference, use batocera.conf language
    if not user_set_language:
        CURRENT_LANGUAGE = get_batocera_language()

    # Load English as fallback
    if "en" not in TRANSLATIONS:
        TRANSLATIONS["en"] = load_translation_file("en")

    # Load current language
    if CURRENT_LANGUAGE != "en" and CURRENT_LANGUAGE not in TRANSLATIONS:
        TRANSLATIONS[CURRENT_LANGUAGE] = load_translation_file(CURRENT_LANGUAGE)

def save_language(lang: str):
    """Save language preference and reload translations"""
    global CURRENT_LANGUAGE, TRANSLATIONS
    try:
        os.makedirs(os.path.dirname(LANGUAGE_FILE), exist_ok=True)
        with open(LANGUAGE_FILE, 'w') as f:
            f.write(lang)
    except Exception:
        pass

    # Update current language
    CURRENT_LANGUAGE = lang

    # Load the new language if not already loaded or force reload
    TRANSLATIONS[lang] = load_translation_file(lang)

def t(key: str) -> str:
    """Translate a key to the current language"""
    # Try current language
    if CURRENT_LANGUAGE in TRANSLATIONS:
        value = TRANSLATIONS[CURRENT_LANGUAGE].get(key)
        if value:
            return value

    # Fallback to English
    if "en" in TRANSLATIONS:
        value = TRANSLATIONS["en"].get(key)
        if value:
            return value

    # Then strings built into BUA, then the key itself
    return BUILTIN_STRINGS.get(key, key)


# English for keys newer than the translation files on GitHub
BUILTIN_STRINGS: Dict[str, str] = {
    "stop_job_title": "Stop it?",
    "stop_job_message": "It is still running. Stopping now can leave it half done.",
    "updater_cannot_check": "Can't check for updates right now ({error}). Check the internet connection and try again.",
    "theme": "Theme",
    "theme_desc": "Change BUA's color palette",
    "theme_blue": "Blue",
    "theme_green": "Green",
    "theme_red": "Red",
    "theme_orange": "Orange",
    "theme_pink": "Pink",
    "theme_purple": "Purple",
    "theme_yellow": "Yellow",
    "theme_gray": "Gray",
    "theme_white": "White",
}

def check_language_exists(lang_data: Tuple[str, str, str], results: list, lock: threading.Lock):
    """Check if a language file exists on GitHub (threaded helper)"""
    name, code, native = lang_data
    github_url = f"{TRANSLATION_BASE_URL}/{code}.json"
    try:
        req = urllib.request.Request(github_url, headers={"User-Agent": "BUA-Installer"}, method='HEAD')
        with urllib.request.urlopen(req, timeout=2) as response:
            if response.status == 200:
                with lock:
                    results.append((name, code, native))
    except Exception:
        # File doesn't exist on GitHub, skip it
        pass

def get_available_languages() -> List[Tuple[str, str, str]]:
    """Get list of available languages as (name, code, native_name) tuples from GitHub"""
    global AVAILABLE_LANGUAGES_CACHE, LANGUAGES_CACHE_CHECKED

    # Return cached result if already checked
    if LANGUAGES_CACHE_CHECKED:
        return AVAILABLE_LANGUAGES_CACHE

    # All potential languages - will be filtered to only show what exists on GitHub
    # Format: (English name, code, native name)
    all_languages = [
        ("Arabic", "ar", "العربية"),
        ("Chinese (Simplified)", "zh", "简体中文"),
        ("Chinese (Traditional)", "zh_TW", "繁體中文"),
        ("Czech", "cs", "Čeština"),
        ("Danish", "da", "Dansk"),
        ("Dutch", "nl", "Nederlands"),
        ("English", "en", "English"),
        ("Finnish", "fi", "Suomi"),
        ("French", "fr", "Français"),
        ("German", "de", "Deutsch"),
        ("Greek", "el", "Ελληνικά"),
        ("Hebrew", "he", "עברית"),
        ("Hindi", "hi", "हिन्दी"),
        ("Hungarian", "hu", "Magyar"),
        ("Indonesian", "id", "Bahasa Indonesia"),
        ("Italian", "it", "Italiano"),
        ("Japanese", "ja", "日本語"),
        ("Korean", "ko", "한국어"),
        ("Malay", "ms", "Bahasa Melayu"),
        ("Norwegian", "no", "Norsk"),
        ("Polish", "pl", "Polski"),
        ("Portuguese", "pt", "Português"),
        ("Portuguese (Brazil)", "pt_BR", "Português (Brasil)"),
        ("Romanian", "ro", "Română"),
        ("Russian", "ru", "Русский"),
        ("Spanish", "es", "Español"),
        ("Swedish", "sv", "Svenska"),
        ("Thai", "th", "ไทย"),
        ("Turkish", "tr", "Türkçe"),
        ("Ukrainian", "uk", "Українська"),
        ("Vietnamese", "vi", "Tiếng Việt"),
    ]

    # Check which languages actually exist on GitHub (in parallel for speed)
    available_languages = []
    lock = threading.Lock()
    threads = []

    for lang_data in all_languages:
        thread = threading.Thread(target=check_language_exists, args=(lang_data, available_languages, lock))
        thread.daemon = True
        thread.start()
        threads.append(thread)

    # Wait for all checks to complete (max 3 seconds total)
    for thread in threads:
        thread.join(timeout=3)

    # Always ensure English is available as fallback
    if not any(lang[1] == "en" for lang in available_languages):
        available_languages.append(("English", "en", "English"))

    # Cache the result
    AVAILABLE_LANGUAGES_CACHE = sorted(available_languages, key=lambda x: x[0])
    LANGUAGES_CACHE_CHECKED = True

    return AVAILABLE_LANGUAGES_CACHE

# Language will be loaded during splash screen
# load_language() - moved to play_splash_and_load()

# ------------------------------
# Installation History Manager
# ------------------------------

HISTORY_FILE = "/userdata/system/add-ons/bua_history.json"

def load_history() -> Dict:
    """Load installation history from file"""
    try:
        if os.path.exists(HISTORY_FILE):
            with open(HISTORY_FILE, 'r') as f:
                return json.load(f)
    except Exception as e:
        print(f"Error loading history: {e}")
    return {}

def save_history(history: Dict):
    """Save installation history to file"""
    try:
        os.makedirs(os.path.dirname(HISTORY_FILE), exist_ok=True)
        with open(HISTORY_FILE, 'w') as f:
            json.dump(history, f, indent=2)
    except Exception as e:
        print(f"Error saving history: {e}")

def mark_installed(app_name: str, success: bool):
    """Mark an app as installed in history"""
    history = load_history()
    if app_name not in history:
        history[app_name] = []
    
    history[app_name].append({
        'date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'success': success
    })
    save_history(history)

def is_installed(app_name: str) -> bool:
    """Check if app has been successfully installed"""
    history = load_history()
    if app_name in history:
        # Check if any installation was successful
        return any(entry['success'] for entry in history[app_name])
    return False

def scan_installed_addons_directory() -> dict:
    """Scan /userdata/system/add-ons directory for installed apps.
    Returns dict mapping app_name -> directory modification timestamp (or None if not found)."""
    addons_dir = "/userdata/system/add-ons"
    found_apps = {}

    try:
        if not os.path.exists(addons_dir):
            return {}

        # List all items in add-ons directory
        items = os.listdir(addons_dir)

        # Match directory/file names against known app names
        for app_name in APPS.keys():
            dir_path = None
            # Check if app name exists as directory or file
            if app_name in items:
                dir_path = os.path.join(addons_dir, app_name)
            # Also check with common variations
            elif app_name.replace(' ', '_') in items:
                dir_path = os.path.join(addons_dir, app_name.replace(' ', '_'))
            elif app_name.replace(' ', '-') in items:
                dir_path = os.path.join(addons_dir, app_name.replace(' ', '-'))

            if dir_path and os.path.exists(dir_path):
                try:
                    # Get modification time of the directory
                    mtime = os.path.getmtime(dir_path)
                    found_apps[app_name] = mtime
                except Exception:
                    found_apps[app_name] = None
    except Exception:
        pass

    return found_apps

def get_last_install_date(app_name: str) -> str:
    """Get the last successful installation date"""
    history = load_history()
    if app_name in history:
        successful = [e for e in history[app_name] if e['success']]
        if successful:
            return successful[-1]['date']
    return None

def mark_uninstalled(app_name: str):
    """Remove an app from installation history"""
    history = load_history()
    if app_name in history:
        del history[app_name]
        save_history(history)

# ------------------------------
# Apps and Install Commands
# ------------------------------
# The app list is app/apps_x86.json in the repo. Add, change or remove apps
# (and the changelog shown after an update) there, not here.

# Base URL for BUA repository scripts
BUA_BASE_URL = "https://raw.githubusercontent.com/batocera-unofficial-addons/batocera-unofficial-addons/main"

APPS_JSON_URL = f"{BUA_BASE_URL}/app/apps_x86.json"

def load_app_list() -> dict:
    """Download the app list from the repo."""
    try:
        print(f"[BUA] Downloading app list from: {APPS_JSON_URL}")
        data_bytes = fetch_url_with_retry(
            APPS_JSON_URL,
            headers={"User-Agent": "BUA-Installer"},
            timeout=10
        )
        data = json.loads(data_bytes.decode('utf-8'))
        if not isinstance(data, dict) or not isinstance(data.get("apps"), list):
            raise ValueError("not an app list")
        return data
    except Exception as e:
        print(f"[BUA] ERROR: Could not load the app list: {e}")
        return {}

def build_app_tables(app_list: dict):
    """Turn the app list into the APPS, DESCRIPTIONS, CATEGORIES and
    UNINSTALL tables the menu uses. The app name is the key in each."""
    apps: Dict[str, str] = {}
    descriptions: Dict[str, str] = {}
    categories: Dict[str, List[str]] = {}
    uninstall: Dict[str, str] = {}
    for entry in app_list.get("apps", []):
        try:
            name = entry["name"]
            apps[name] = entry["install"]
        except (KeyError, TypeError):
            continue
        if entry.get("description"):
            descriptions[name] = entry["description"]
        for category in entry.get("categories", []):
            categories.setdefault(category, []).append(name)
        if entry.get("uninstall"):
            uninstall[name] = entry["uninstall"]
    return apps, descriptions, categories, uninstall

# The app list is downloaded while the splash plays (load_app_tables), so a
# slow network doesn't hold up the window opening. These stay the same
# objects and are filled in place, so code holding them sees the list.
APP_LIST: dict = {}
CHANGELOG = ""
APPS: Dict[str, str] = {}
DESCRIPTIONS: Dict[str, str] = {}
CATEGORIES: Dict[str, List[str]] = {}
UNINSTALL: Dict[str, str] = {}
# Logos named in the app list ("logo": image URL), for add-ons whose
# installer and files live outside this repo
LOGO_URLS: Dict[str, str] = {}


def load_app_tables():
    """Download the app list and fill the tables the menu uses."""
    global CHANGELOG
    data = load_app_list()
    apps, descriptions, categories, uninstall = build_app_tables(data)
    APP_LIST.clear(); APP_LIST.update(data)
    APPS.clear(); APPS.update(apps)
    DESCRIPTIONS.clear(); DESCRIPTIONS.update(descriptions)
    CATEGORIES.clear(); CATEGORIES.update(categories)
    UNINSTALL.clear(); UNINSTALL.update(uninstall)
    LOGO_URLS.clear()
    LOGO_URLS.update({e["name"]: e["logo"] for e in data.get("apps", [])
                      if isinstance(e, dict) and e.get("name") and e.get("logo")})
    CHANGELOG = str(data.get("changelog", "")).strip()

def get_top_level() -> List[Tuple[str, str]]:
    """Generate top-level menu items with current language translations"""
    return [
        (t("games"), t("games_desc")),
        (t("windows_freeware"), t("windows_freeware_desc")),
        (t("game_utilities"), t("game_utilities_desc")),
        (t("system_utilities"), t("system_utilities_desc")),
        (t("developer_tools"), t("developer_tools_desc")),
        (t("docker_menu"), t("docker_menu_desc")),
        (t("custom_wine"), t("custom_wine_desc")),
        (t("updater"), t("updater_desc")),
        (t("doctor"), t("doctor_desc")),
        (t("settings"), t("settings_desc")),
        (t("exit"), t("exit_desc")),
    ]

# TOP_LEVEL will be initialized after translations load in play_splash_and_load()
TOP_LEVEL = None

# BUA Doctor (main screen): downloads and runs the latest checks each time
DOCTOR_CMD = "curl -fsSL https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/bua-doctor/bua-doctor.sh | bash"

SPECIAL_TOPLEVEL_RUN: Dict[str, str] = {
    # "Windows Freeware" and "Docker Menu" integrated as categories in the UI
}

# ------------------------------
# Pygame UI helpers
# ------------------------------

pygame.init()
pygame.mouse.set_visible(False)
# Window caption will be set after translations load in play_splash_and_load()

def load_saved_cards_per_page():
    """Load saved cards per page preference"""
    global CARDS_PER_PAGE
    try:
        if os.path.exists(CARDS_PER_PAGE_FILE):
            with open(CARDS_PER_PAGE_FILE, 'r') as f:
                value = f.read().strip()
                if value:
                    CARDS_PER_PAGE = value
                    return value
    except Exception:
        pass
    return DEFAULT_CARDS_PER_PAGE

def save_cards_per_page(value: str):
    """Save cards per page preference (e.g., 'auto', '3', '5', '7')"""
    global CARDS_PER_PAGE
    try:
        os.makedirs(os.path.dirname(CARDS_PER_PAGE_FILE), exist_ok=True)
        with open(CARDS_PER_PAGE_FILE, 'w') as f:
            f.write(value)
        CARDS_PER_PAGE = value
    except Exception:
        pass

def load_saved_resolution():
    """Load saved resolution preference"""
    try:
        if os.path.exists(RESOLUTION_FILE):
            with open(RESOLUTION_FILE, 'r') as f:
                res = f.read().strip()
                if res and 'x' in res:
                    parts = res.split('x')
                    return int(parts[0]), int(parts[1])
    except Exception:
        pass
    return None

def save_resolution(width: int, height: int):
    """Save resolution preference"""
    try:
        os.makedirs(os.path.dirname(RESOLUTION_FILE), exist_ok=True)
        with open(RESOLUTION_FILE, 'w') as f:
            f.write(f"{width}x{height}")
    except Exception:
        pass

def get_visible_items(list_h: int, item_h: int) -> int:
    """Calculate number of visible items based on user preference.
    If CARDS_PER_PAGE is 'auto', calculate based on available space.
    Otherwise, use the specified number."""
    global CARDS_PER_PAGE
    try:
        if CARDS_PER_PAGE == "auto":
            return max(1, list_h // item_h)
        else:
            return max(1, int(CARDS_PER_PAGE))
    except Exception:
        return max(1, list_h // item_h)

def should_show_changelog() -> bool:
    """Check if changelog should be shown (has content and hasn't been shown for this version)."""
    if not CHANGELOG or not CHANGELOG.strip():
        return False

    # Hash the current changelog content
    current_hash = hashlib.md5(CHANGELOG.encode('utf-8')).hexdigest()

    # Check if we've shown this version before
    try:
        if os.path.exists(CHANGELOG_HASH_FILE):
            with open(CHANGELOG_HASH_FILE, 'r') as f:
                shown_hash = f.read().strip()
                if shown_hash == current_hash:
                    return False  # Already shown this changelog
    except Exception:
        pass

    return True

def mark_changelog_shown():
    """Mark the current changelog as shown by saving its hash."""
    try:
        current_hash = hashlib.md5(CHANGELOG.encode('utf-8')).hexdigest()
        os.makedirs(os.path.dirname(CHANGELOG_HASH_FILE), exist_ok=True)
        with open(CHANGELOG_HASH_FILE, 'w') as f:
            f.write(current_hash)
    except Exception:
        pass

# Safe exit function that properly releases KMS/DRM resources
def clean_exit(code=0):
    pygame.display.quit()
    pygame.quit()
    sys.exit(code)

# Safe display initialization that never corrupts the Batocera framebuffer
def init_display():
    global screen, W, H, UI_SCALE

    # Windowed mode for development/testing if needed
    if os.environ.get("BUA_WINDOWED"):
        size = (1280, 720)
        screen = pygame.display.set_mode(size, pygame.RESIZABLE)
    else:
        # Use native resolution (matches working display.py approach)
        display_info = pygame.display.Info()
        screen_width = display_info.current_w
        screen_height = display_info.current_h
        screen = pygame.display.set_mode((screen_width, screen_height))

    W, H = screen.get_size()
    UI_SCALE = max(1.0, min(W / 1280.0, H / 720.0))

def S(n: int) -> int:
    return int(round(n * UI_SCALE))

init_display()
clock = pygame.time.Clock()

def load_fonts():
    # DejaVu Sans for primary UI - good Latin/Cyrillic/Greek coverage
    # Note: DejaVu Sans doesn't support Arabic, Hebrew, CJK, Indic scripts
    # Those will show as squares in language names, but that's acceptable
    # since we show "English (Native)" format anyway

    primary = pygame.font.SysFont("DejaVu Sans", 24)
    small = pygame.font.SysFont("DejaVu Sans", 18)
    big = pygame.font.SysFont("DejaVu Sans", 36, bold=True)
    return primary, small, big

FONT, FONT_SMALL, FONT_BIG = load_fonts()

# Rounder, more modern faces that ship with Batocera's EmulationStation.
MODERN_FONT_BOLD = (
    "/usr/share/emulationstation/themes/es-theme-carbon/art/fonts/Cabin-Bold.ttf",
    "/usr/share/emulationstation/resources/Rubik-Regular.ttf",
)
MODERN_FONT_REGULAR = (
    "/usr/share/emulationstation/resources/Rubik-Regular.ttf",
    "/usr/share/emulationstation/themes/es-theme-carbon/art/fonts/Cabin-Regular.ttf",
)

def load_console_fonts():
    """Fonts for the console-style home and app grids. Unlike load_fonts(),
    these scale with the screen, so tiles look the same at 720p and 4K."""
    def sys_font(size: int, bold: bool = False):
        for path in (MODERN_FONT_BOLD if bold else MODERN_FONT_REGULAR):
            if os.path.exists(path):
                try:
                    return pygame.font.Font(path, S(size))
                except Exception:
                    pass
        return pygame.font.SysFont("DejaVu Sans", S(size), bold=bold)
    return {
        "hero": sys_font(30, bold=True),
        "tile": sys_font(20, bold=True),
        "body": sys_font(17),
        "small": sys_font(14),
        "monogram": sys_font(34, bold=True),
        "monogram_small": sys_font(18, bold=True),
        "monogram_big": sys_font(48, bold=True),
    }

UI_FONTS = load_console_fonts()

# Batocera brand-inspired palette
# Near-black blue background, raised slate tiles, bright blue accent.
# These are the "blue" theme. Settings > Theme changes them through
# apply_theme(); drawing code reads them every frame, so a change shows at once.
BG = (10, 13, 18)
CARD = (27, 35, 45)
CARD_HI = (36, 48, 62)
ACCENT = (58, 166, 255)
FG = (236, 242, 248)
MUTED = (139, 152, 166)
SELECT = (58, 166, 255)
SUCCESS = (76, 205, 140)
FOOTER_BG = (6, 8, 12)
BG_TOP = (16, 22, 32)         # top of the background gradient
PANEL_DARK = (17, 23, 31)     # message boxes, unselected options
LINE = (34, 45, 58)           # footer separator
DIALOG_FILL = (24, 31, 41)
DIALOG_BORDER = (48, 62, 80)
TRACK = (44, 58, 74)          # progress tracks, separators
FIELD = (14, 19, 26)          # text fields, log panel
ICON_IDLE = (172, 184, 198)   # icons on unselected rows
QUEUE_IDLE = (30, 64, 104)    # "Start install" button when not selected
CHIP_FG = (205, 230, 255)     # "Queued" chip
CHIP_BG = (26, 70, 120)
TEXT_SOFT = (196, 206, 218)   # dialog and log text
TEXT_MSG = (210, 215, 225)
TEXT_FAINT = (92, 108, 126)   # placeholders
LOGO_PANEL = (16, 22, 30)     # behind add-on logos
ON_ACCENT = FG                # text drawn on an accent fill

# The neutrals above, as the blue theme has them; other themes tint these
_BLUE_NEUTRALS = {name: globals()[name] for name in (
    "BG", "CARD", "CARD_HI", "FG", "MUTED", "FOOTER_BG", "BG_TOP", "PANEL_DARK",
    "LINE", "DIALOG_FILL", "DIALOG_BORDER", "TRACK", "FIELD", "ICON_IDLE",
    "QUEUE_IDLE", "CHIP_FG", "CHIP_BG", "TEXT_SOFT", "TEXT_MSG", "TEXT_FAINT",
    "LOGO_PANEL")}

THEME_FILE = "/userdata/system/add-ons/bua_theme.txt"
DEFAULT_THEME = "blue"
# Theme name -> accent color. The dark neutrals take the accent's hue;
# gray and white use plain grays.
THEMES: Dict[str, Tuple[int, int, int]] = {
    "blue": (58, 166, 255),
    "green": (46, 204, 113),
    "red": (235, 77, 75),
    "orange": (255, 140, 40),
    "pink": (255, 92, 170),
    "purple": (155, 100, 255),
    "yellow": (250, 204, 50),
    "gray": (150, 158, 168),
    "white": (240, 242, 246),
}
THEME = DEFAULT_THEME


def _luminance(rgb) -> float:
    def lin(c):
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _tint(rgb, hue: float, sat_scale: float):
    import colorsys
    _h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
    r, g, b = colorsys.hsv_to_rgb(hue, s * sat_scale, v)
    return (round(r * 255), round(g * 255), round(b * 255))


def apply_theme(name: str):
    """Switch the palette to a theme (unknown names fall back to blue)."""
    global THEME, ACCENT, SELECT, ON_ACCENT
    import colorsys
    if name not in THEMES:
        name = DEFAULT_THEME
    THEME = name
    accent = THEMES[name]
    if name == DEFAULT_THEME:
        neutrals = dict(_BLUE_NEUTRALS)
    else:
        hue = colorsys.rgb_to_hsv(*(c / 255 for c in accent))[0]
        sat = 0.0 if name in ("gray", "white") else 1.0
        neutrals = {k: _tint(v, hue, sat) for k, v in _BLUE_NEUTRALS.items()}
    globals().update(neutrals)
    ACCENT = accent
    # Light accents (green, orange, yellow, white) get dark text on them, and
    # selected options, which carry white text, a darker shade of the accent
    if _luminance(accent) > 0.4:
        ON_ACCENT = neutrals["BG"]
        SELECT = tuple(round(a * 0.45 + b * 0.55) for a, b in zip(accent, neutrals["BG"]))
    else:
        ON_ACCENT = neutrals["FG"]
        SELECT = accent
    if BACKGROUND_SURF is not None:
        build_background()


def load_saved_theme():
    try:
        with open(THEME_FILE, "r") as f:
            apply_theme(f.read().strip())
    except Exception:
        apply_theme(DEFAULT_THEME)


def save_theme(name: str):
    try:
        os.makedirs(os.path.dirname(THEME_FILE), exist_ok=True)
        with open(THEME_FILE, "w") as f:
            f.write(name)
    except Exception as e:
        print(f"[BUA] Could not save theme: {e}")

# ---------- Assets & Background ----------
LOGO_SURF = None
WHEEL_SURF = None
BACKGROUND_SURF = None  # Will be created in init_assets()
BUTTON_ICONS: Dict[str, pygame.Surface] = {}
# You can point to hosted images via per-key envs (e.g. BUA_BTN_A_URL)
# or set a common base URL via BUA_BTN_BASE_URL where files are named as below.
DEFAULT_BUTTONS_BASE_URL = os.environ.get("BUA_BTN_BASE_URL") or \
    "https://raw.githubusercontent.com/batocera-unofficial-addons/batocera-unofficial-addons/main/app/extra"

# Controller style detection and mapping
PAD_STYLE = "xbox"  # xbox | playstation | nintendo | generic | keyboard
# Optional user override set from Settings (None => auto/detect/env)
PAD_STYLE_USER_OVERRIDE: str | None = None
# Map logical A/B/X/Y prompts to icon keys by style (for rendering)
STYLE_ICON_MAP: Dict[str, Dict[str, str]] = {
    "xbox": {"A": "A", "B": "B", "X": "X", "Y": "Y"},
    "playstation": {"A": "CROSS", "B": "CIRCLE", "X": "SQUARE", "Y": "TRIANGLE"},
    # For Nintendo, physical labels are A(right), B(bottom), X(top), Y(left).
    # Map logical buttons to Nintendo icons by position: A(bottom)->B, B(back)->A, X(left)->Y, Y(top)->X.
    "nintendo": {"A": "B", "B": "A", "X": "Y", "Y": "X"},
    "generic": {"A": "A", "B": "B", "X": "X", "Y": "Y"},
    "keyboard": {"A": "A", "B": "B", "X": "X", "Y": "Y"},
}

# Runtime joystick button mapping (for input)
# This normalizes diverse controller layouts into logical buttons.
# Values can be overridden with environment variables, e.g. BUA_BTN_START=9
BTN_A = 0
BTN_B = 1
BTN_X = 2
BTN_Y = 3
BTN_LB = 4
BTN_RB = 5
BTN_BACK = 6
BTN_START = 7

def _env_int(name: str, default: int) -> int:
    try:
        val = os.environ.get(name)
        if val is None:
            return default
        return int(val)
    except Exception:
        return default

def update_button_mapping():
    """Update global BTN_* constants from environment variables only.
    No default mappings - buttons must be set via manual mapping or env vars."""
    global BTN_A, BTN_B, BTN_X, BTN_Y, BTN_LB, BTN_RB, BTN_BACK, BTN_START
    # Only use environment variables, no fallback defaults
    BTN_A    = _env_int("BUA_BTN_A",    0)
    BTN_B    = _env_int("BUA_BTN_B",    1)
    BTN_X    = _env_int("BUA_BTN_X",    2)
    BTN_Y    = _env_int("BUA_BTN_Y",    3)
    BTN_LB   = _env_int("BUA_BTN_LB",   4)
    BTN_RB   = _env_int("BUA_BTN_RB",   5)
    BTN_BACK = _env_int("BUA_BTN_BACK", 6)
    BTN_START= _env_int("BUA_BTN_START",7)

# ------------------------------
# Optional: manual button mapper
# ------------------------------

# Where to persist a manual button map
CONTROLS_FILE = "/userdata/system/add-ons/bua_controls.json"

def _load_saved_button_map() -> dict:
    try:
        if os.path.exists(CONTROLS_FILE):
            with open(CONTROLS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f) or {}
                if isinstance(data, dict):
                    return data
    except Exception:
        pass
    return {}

def _apply_saved_button_map_if_any() -> bool:
    """If a manual mapping exists, apply it by setting env vars and updating globals.
    Returns True if applied.
    """
    data = _load_saved_button_map()
    required = ["A","B","X","Y","LB","RB","BACK","START"]
    if all(k in data and isinstance(data[k], int) for k in required):
        os.environ["BUA_BTN_A"] = str(data["A"])  # type: ignore[arg-type]
        os.environ["BUA_BTN_B"] = str(data["B"])  # type: ignore[arg-type]
        os.environ["BUA_BTN_X"] = str(data["X"])  # type: ignore[arg-type]
        os.environ["BUA_BTN_Y"] = str(data["Y"])  # type: ignore[arg-type]
        os.environ["BUA_BTN_LB"] = str(data["LB"])  # type: ignore[arg-type]
        os.environ["BUA_BTN_RB"] = str(data["RB"])  # type: ignore[arg-type]
        os.environ["BUA_BTN_BACK"] = str(data["BACK"])  # type: ignore[arg-type]
        os.environ["BUA_BTN_START"] = str(data["START"])  # type: ignore[arg-type]
        # Lock into a generic style label to avoid flipping icons unexpectedly
        os.environ["BUA_PAD_STYLE"] = os.environ.get("BUA_PAD_STYLE", "generic")
        # Recompute globals
        update_button_mapping()
        return True
    return False

def _save_button_map(mapping: dict) -> None:
    try:
        os.makedirs(os.path.dirname(CONTROLS_FILE), exist_ok=True)
        with open(CONTROLS_FILE, "w", encoding="utf-8") as f:
            json.dump(mapping, f, indent=2)
    except Exception:
        pass

def run_manual_button_mapper() -> bool:
    """Blocking mini-wizard to manually map controller buttons.
    Returns True if a complete map was saved and applied.
    """
    if pygame.joystick.get_count() <= 0:
        return False

    order = [
        ("A", t("btn_desc_a")),
        ("B", t("btn_desc_b")),
        ("X", t("btn_desc_x")),
        ("Y", t("btn_desc_y")),
        ("LB", t("btn_desc_lb")),
        ("RB", t("btn_desc_rb")),
        ("BACK", t("btn_desc_back")),
        ("START", t("btn_desc_start")),
    ]
    mapping: dict[str,int] = {}

    hold_ms_required = 500
    last = None
    progress = 0
    start_ts = 0

    # Simple overlay panel renderer
    def draw_panel(title: str, desc: str, prog: float):
        draw_background(screen)
        cx, cy = W//2, H//2
        box_w, box_h = min(S(700), W - S(80)), S(280)
        rect = pygame.Rect(cx - box_w//2, cy - box_h//2, box_w, box_h)
        pygame.draw.rect(screen, CARD, rect, border_radius=12)
        pygame.draw.rect(screen, SELECT, rect, width=3, border_radius=12)
        draw_text(screen, t("controller_setup"), FONT_BIG, FG, (rect.x + S(16), rect.y + S(12)))
        draw_text(screen, title, FONT, FG, (rect.x + S(16), rect.y + S(64)))
        draw_text(screen, desc, FONT_SMALL, MUTED, (rect.x + S(16), rect.y + S(96)))
        # progress bar
        bar_x, bar_y, bar_w, bar_h = rect.x + S(16), rect.y + box_h - S(60), box_w - S(32), S(20)
        pygame.draw.rect(screen, PANEL_DARK, (bar_x, bar_y, bar_w, bar_h), border_radius=6)
        fill_w = int(bar_w * max(0.0, min(1.0, prog)))
        if fill_w > 0:
            pygame.draw.rect(screen, ACCENT, (bar_x, bar_y, fill_w, bar_h), border_radius=6)
        pygame.draw.rect(screen, (200,200,210), (bar_x, bar_y, bar_w, bar_h), width=2, border_radius=6)
        pygame.display.flip()

    idx = 0
    # Consume stale events
    pygame.event.get()
    while idx < len(order):
        label, desc = order[idx]
        title = t("hold_button_for").format(label=label)
        draw_panel(title, desc, progress/hold_ms_required)
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return False
            # Allow cancel with Escape or B/Back
            if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
                return False
            if e.type == pygame.JOYBUTTONDOWN:
                if last is None:
                    last = (e.button, pygame.time.get_ticks())
                    start_ts = last[1]
                elif last and last[0] != e.button:
                    # restart hold if changed
                    last = (e.button, pygame.time.get_ticks())
                    start_ts = last[1]
            if e.type == pygame.JOYBUTTONUP:
                if last and e.button == last[0]:
                    last = None
                    progress = 0
        if last is not None:
            now = pygame.time.get_ticks()
            progress = now - start_ts
            draw_panel(title, desc, progress/hold_ms_required)
            if progress >= hold_ms_required:
                mapping[label] = last[0]
                last = None
                progress = 0
                idx += 1
                # small debounce delay
                pygame.time.wait(200)
        pygame.time.wait(10)

    # Persist and apply
    _save_button_map(mapping)
    _apply_saved_button_map_if_any()
    return True

def set_pad_style_choice(choice: str) -> None:
    """Set or clear the user-selected controller layout.
    choice: 'auto', 'xbox', 'playstation', 'nintendo', 'generic'
    """
    global PAD_STYLE_USER_OVERRIDE, PAD_STYLE
    choice = (choice or "").strip().lower()
    if choice == "auto":
        PAD_STYLE_USER_OVERRIDE = None
        PAD_STYLE = detect_pad_style()
    elif choice in ("xbox", "playstation", "nintendo", "generic"):
        PAD_STYLE_USER_OVERRIDE = choice
        PAD_STYLE = choice
    else:
        # Ignore invalid, keep current
        return
    update_button_mapping()

# Keyboard hint mapping for visible prompts when no gamepad
KEYBOARD_HINT_MAP: Dict[str, str] = {
    "A": "Enter",
    "B": "Esc",
    "X": "X",
    "Y": "A",  # Select all
    "START": "Space",
    "LB": "PgUp",
    "RB": "PgDn",
    "BACK": "AltGr",
}
def _try_load(path: str):
    try:
        return pygame.image.load(path).convert_alpha()
    except Exception:
        return None


# UI images (logo, button icons) are kept on disk, so a launch loads them
# from there instead of downloading each one again. They are refreshed in
# the background, and a changed image shows from the next launch on.
UI_CACHE_DIR = "/userdata/system/add-ons/bua_ui_cache"
_ui_cache_hits: set = set()
_ui_fresh: set = set()      # downloaded during this launch
_ui_cache_lock = threading.Lock()


def _ui_cache_path(url: str) -> str:
    return os.path.join(UI_CACHE_DIR, hashlib.md5(url.encode("utf-8")).hexdigest())


def _ui_download(url: str) -> bytes:
    """Download a UI image and store it in the cache. Raises on failure."""
    data = fetch_url_with_retry(
        url,
        headers={"User-Agent": "BUA-Icons"},
        timeout=5,
        retries=0  # No retries for icons - fail fast and try next fallback
    )
    path = _ui_cache_path(url)
    try:
        os.makedirs(UI_CACHE_DIR, exist_ok=True)
        tmp = f"{path}.{threading.get_ident()}.tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)  # readers see the old file or the new one, never half
        with _ui_cache_lock:
            _ui_fresh.add(url)
    except OSError:
        pass
    return data


def _ui_image_bytes(url: str) -> bytes:
    """The cached copy of a UI image if there is one, else download it."""
    try:
        with open(_ui_cache_path(url), "rb") as f:
            data = f.read()
        if data:
            with _ui_cache_lock:
                _ui_cache_hits.add(url)
            return data
    except OSError:
        pass
    return _ui_download(url)


def _ui_prefetch(urls: List[str]):
    """Get the images the UI is known to use at once, in parallel, so loading
    them one by one afterwards finds them on disk."""
    missing = [u for u in urls if not os.path.exists(_ui_cache_path(u))]
    if not missing:
        return
    from concurrent.futures import ThreadPoolExecutor

    def get(u):
        try:
            _ui_download(u)
        except Exception:
            pass
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(get, missing))


def _ui_refresh_cached():
    """Download again, in the background, the images this launch took from
    the cache, so changes in the repo reach the next launch."""
    def worker():
        with _ui_cache_lock:
            urls = list(_ui_cache_hits - _ui_fresh)
        from concurrent.futures import ThreadPoolExecutor

        def get(u):
            try:
                _ui_download(u)
            except Exception:
                pass
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(get, urls))
    threading.Thread(target=worker, daemon=True).start()


def _from_url(url: str | None, verbose: bool = False):
    """
    Load an image from URL, using the on-disk UI cache.
    Set verbose=True to print error messages (useful for critical resources).
    By default, errors are silent since this is often used with fallback URLs.
    """
    if not url:
        return None
    try:
        data = _ui_image_bytes(url)
        if verbose:
            print(f"[BUA] Successfully downloaded: {url}")
        return pygame.image.load(io.BytesIO(data)).convert_alpha()
    except Exception:
        # Silent failure - this is expected when trying multiple fallback URLs
        return None

def init_assets():
    global LOGO_SURF, WHEEL_SURF, BACKGROUND_SURF, BUTTON_ICONS
    LOGO_SURF = None
    WHEEL_SURF = None
    BUTTON_ICONS = {}
    if DEFAULT_BUTTONS_BASE_URL:
        _base = DEFAULT_BUTTONS_BASE_URL.rstrip("/") + "/"
        _ui_prefetch([_base + n for n in (
            "batocera-unofficial-addons.png", "batocera-unofficial-addons-wheel.png",
            "btn_A.png", "btn_B.png", "btn_X.png", "btn_Y.png",
            "btn_cro.png", "btn_cir.png", "btn_squ.png", "btn_tri.png",
            "play-button.png", "btn_sel.png", "btn_lb.png", "btn_rb.png",
        )])
    # Preferred watermark/background logo (try hosted first)
    if DEFAULT_BUTTONS_BASE_URL:
        remote_logo = _from_url(DEFAULT_BUTTONS_BASE_URL.rstrip("/") + "/batocera-unofficial-addons.png")
        if remote_logo is not None:
            LOGO_SURF = remote_logo
    if LOGO_SURF is None:
        logo_candidates = [
            os.path.join(os.sep, "images", "BatoceraUnofficialAddons.png"),
            os.path.join("images", "BatoceraUnofficialAddons.png"),
            os.path.join("assets", "logo.png"),
            "logo.png",
            os.path.join("assets", "images", "logo.png"),
            os.path.join("images", "batocera-unofficial-addons.png"),
        ]
        for p in logo_candidates:
            if os.path.exists(p):
                surf = _try_load(p)
                if surf is not None:
                    LOGO_SURF = surf
                    break

    # Top bar text-replacement (Wheel) image
    if DEFAULT_BUTTONS_BASE_URL:
        remote_wheel = _from_url(DEFAULT_BUTTONS_BASE_URL.rstrip("/") + "/batocera-unofficial-addons-wheel.png")
        if remote_wheel is not None:
            WHEEL_SURF = remote_wheel
    if WHEEL_SURF is None:
        wheel_candidates = [
            os.path.join(os.sep, "images", "BatoceraUnofficialAddons_Wheel.png"),
            os.path.join("images", "BatoceraUnofficialAddons_Wheel.png"),
            os.path.join("images", "batocera-unofficial-addons-wheel.png"),
        ]
        for p in wheel_candidates:
            if os.path.exists(p):
                surf = _try_load(p)
                if surf is not None:
                    WHEEL_SURF = surf
                    break

    # Optional ABXY icons
    # 1) Try explicit per-key hosted URLs
    for key in ("A", "B", "X", "Y"):
        if key in BUTTON_ICONS:
            continue
        env_url = os.environ.get(f"BUA_BTN_{key}_URL")
        surf = _from_url(env_url)
        if surf is not None:
            BUTTON_ICONS[key] = surf

    # 2) Try files if not provided by base64
    base_dirs = [
        os.path.join(os.sep, "images", "buttons"),
        os.path.join("images", "buttons"),
        os.path.join("assets", "buttons"),
        "images",
        "assets",
        os.curdir,
    ]
    name_patterns = [
        "btn_{k}.png",
        "button_{k}.png",
        "{k}.png",
        "abxy_{k}.png",
    ]
    for key in ("a", "b", "x", "y"):
        if key.upper() in BUTTON_ICONS:
            continue
        env_key = os.environ.get(f"BUA_BTN_{key.upper()}")
        surf = None
        if env_key and os.path.exists(env_key):
            surf = _try_load(env_key)
        if surf is None:
            for d in base_dirs:
                for pat in name_patterns:
                    p = os.path.join(d, pat.format(k=key))
                    if os.path.exists(p):
                        surf = _try_load(p)
                        if surf is not None:
                            break
                if surf is not None:
                    break
        if surf is not None:
            BUTTON_ICONS[key.upper()] = surf

    # 2b) Try a common hosted base URL if provided
    if DEFAULT_BUTTONS_BASE_URL:
        for key in ("a", "b", "x", "y"):
            kU = key.upper()
            if kU in BUTTON_ICONS:
                continue
            # include uppercase/hyphen variants preferred by the repo
            repo_names = [
                f"btn_{key.upper()}.png",
                f"btn-{key.upper()}.png",
            ]
            tried = repo_names + name_patterns
            for pat in tried:
                # pat may already be a full name
                if "{k}" in pat:
                    fname = pat.format(k=key)
                else:
                    fname = pat
                url = DEFAULT_BUTTONS_BASE_URL.rstrip("/") + "/" + fname
                surf = _from_url(url)
                if surf is not None:
                    BUTTON_ICONS[kU] = surf
                    break

    # Load PlayStation synonyms (CROSS/CIRCLE/SQUARE/TRIANGLE) from URLs/files
    ps_keys = ["CROSS", "CIRCLE", "SQUARE", "TRIANGLE"]
    # per-key URL
    for key in ps_keys:
        if key in BUTTON_ICONS:
            continue
        env_url = os.environ.get(f"BUA_BTN_{key}_URL")
        surf = _from_url(env_url)
        if surf is not None:
            BUTTON_ICONS[key] = surf
    # common base URL
    if DEFAULT_BUTTONS_BASE_URL:
        # Exact names from the provided repo
        direct_map = {
            "cross": "btn_cro.png",
            "circle": "btn_cir.png",
            "square": "btn_squ.png",
            "triangle": "btn_tri.png",
        }
        ps_name_patterns = [
            "ps_{k}.png",
            "playstation_{k}.png",
            "button_{k}.png",
        ]
        for key in ["cross", "circle", "square", "triangle"]:
            kU = key.upper()
            if kU in BUTTON_ICONS:
                continue
            # try exact repo filename first
            url = DEFAULT_BUTTONS_BASE_URL.rstrip("/") + "/" + direct_map[key]
            surf = _from_url(url)
            if surf is not None:
                BUTTON_ICONS[kU] = surf
                continue
            for pat in ps_name_patterns:
                url = DEFAULT_BUTTONS_BASE_URL.rstrip("/") + "/" + pat.format(k=key)
                surf = _from_url(url)
                if surf is not None:
                    BUTTON_ICONS[kU] = surf
                    break

    # 3) As a final fallback, procedurally draw simple ABXY icons
    def make_icon(fill_dir: str) -> pygame.Surface:
        size = 96
        surf = pygame.Surface((size, size), pygame.SRCALPHA)
        cx, cy = size // 2, size // 2
        r = size // 2 - 2
        # Diamond (rotated square)
        pts = [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
        pygame.draw.polygon(surf, (255, 255, 255), pts)
        pygame.draw.polygon(surf, (0, 0, 0), pts, width=4)
        # Circle positions
        off = r - 22
        positions = {
            "Y": (cx, cy - off),
            "B": (cx + off, cy),
            "A": (cx, cy + off),
            "X": (cx - off, cy),
        }
        for k, (px, py) in positions.items():
            if k == fill_dir:
                pygame.draw.circle(surf, (0, 0, 0), (px, py), 14)
                pygame.draw.circle(surf, (0, 0, 0), (px, py), 14, width=2)
            else:
                pygame.draw.circle(surf, (0, 0, 0), (px, py), 14, width=3)
                pygame.draw.circle(surf, (255, 255, 255), (px, py), 13, width=0)
        return surf

    for key in ("A", "B", "X", "Y"):
        if key not in BUTTON_ICONS:
            BUTTON_ICONS[key] = make_icon(key)

    # Load Start/Play icon for Start button if available
    if "START" not in BUTTON_ICONS:
        # Try hosted play-button.png first
        play_url = DEFAULT_BUTTONS_BASE_URL.rstrip("/") + "/play-button.png" if DEFAULT_BUTTONS_BASE_URL else None
        start_surf = _from_url(play_url)
        if start_surf is None:
            # Look in local common paths
            for p in [
                os.path.join("images", "play-button.png"),
                os.path.join("assets", "play-button.png"),
                "play-button.png",
            ]:
                if os.path.exists(p):
                    start_surf = _try_load(p)
                    if start_surf is not None:
                        break
        if start_surf is not None:
            BUTTON_ICONS["START"] = start_surf

    # Load Back/Select icon if available (e.g., btn_sel.png on the hosted repo)
    if "BACK" not in BUTTON_ICONS:
        back_candidates = [
            "btn_sel.png",
            "select.png",
            "btn_back.png",
            "back.png",
        ]
        back_surf = None
        # Try hosted first
        if DEFAULT_BUTTONS_BASE_URL:
            for n in back_candidates:
                url = DEFAULT_BUTTONS_BASE_URL.rstrip("/") + "/" + n
                back_surf = _from_url(url)
                if back_surf is not None:
                    break
        # Local fallbacks
        if back_surf is None:
            for n in back_candidates:
                for p in [os.path.join("images", n), os.path.join("assets", n), n]:
                    if os.path.exists(p):
                        back_surf = _try_load(p)
                        if back_surf is not None:
                            break
                if back_surf is not None:
                    break
        if back_surf is not None:
            BUTTON_ICONS["BACK"] = back_surf

    # Load shoulder button icons (LB/RB) if available
    if "LB" not in BUTTON_ICONS or "RB" not in BUTTON_ICONS:
        def try_load_button(filename: str):
            # Try remote URL first
            if DEFAULT_BUTTONS_BASE_URL:
                url = DEFAULT_BUTTONS_BASE_URL.rstrip("/") + "/" + filename
                surf = _from_url(url)
                if surf is not None:
                    return surf
            # Local fallbacks
            for p in [os.path.join("images", filename), os.path.join("assets", filename), filename]:
                if os.path.exists(p):
                    s = _try_load(p)
                    if s is not None:
                        return s
            return None

        if "LB" not in BUTTON_ICONS:
            lb_surf = try_load_button("btn_lb.png")
            if lb_surf is not None:
                BUTTON_ICONS["LB"] = lb_surf
        if "RB" not in BUTTON_ICONS:
            rb_surf = try_load_button("btn_rb.png")
            if rb_surf is not None:
                BUTTON_ICONS["RB"] = rb_surf

    build_background()
    _ui_refresh_cached()


def build_background():
    """A dark vertical gradient in the theme's hue with a soft accent glow in
    the top-left corner, like a console dashboard."""
    global BACKGROUND_SURF
    surf = pygame.Surface((W, H)).convert()
    top, bottom = BG_TOP, BG
    for i in range(H):
        f = i / max(1, H - 1)
        color = tuple(int(top[c] + (bottom[c] - top[c]) * f) for c in range(3))
        pygame.draw.line(surf, color, (0, i), (W, i))
    # Drawn small and scaled up, so the glow comes out smooth and cheap
    glow_small = pygame.Surface((64, 36), pygame.SRCALPHA)
    for r in range(28, 0, -1):
        pygame.draw.circle(glow_small, (*ACCENT, int(5 * (28 - r) / 28) + 1), (8, 4), r)
    surf.blit(pygame.transform.smoothscale(glow_small, (W, H)), (0, 0))
    BACKGROUND_SURF = surf

def draw_background(surf):
    if BACKGROUND_SURF is not None:
        surf.blit(BACKGROUND_SURF, (0, 0))
    else:
        # Fallback if assets haven't loaded yet
        surf.fill(BG)

# Assets will be loaded during splash screen
# init_assets() - moved to play_splash_and_load()

# Handle window resizing (windowed mode only - safe for testing)
def handle_resize(new_w: int, new_h: int):
    if not os.environ.get("BUA_WINDOWED"):
        return
    global screen, W, H, UI_SCALE, FONT, FONT_SMALL, FONT_BIG, UI_FONTS
    # Safe for windowed mode - does not affect KMS/DRM
    screen = pygame.display.set_mode((new_w, new_h), pygame.RESIZABLE)
    W, H = screen.get_size()
    UI_SCALE = max(1.0, min(W / 1280.0, H / 720.0))
    FONT, FONT_SMALL, FONT_BIG = load_fonts()
    UI_FONTS = load_console_fonts()
    init_assets()

# Controller support
pygame.joystick.init()
JOYS = [pygame.joystick.Joystick(i) for i in range(pygame.joystick.get_count())]
for j in JOYS:
    j.init()
LAST_JOY_COUNT = pygame.joystick.get_count()

# Analog stick support for navigation (for arcade cabinets without dpad)
ANALOG_DEADZONE = 0.5  # Threshold for detecting stick movement
ANALOG_REPEAT_DELAY = 0.15  # Seconds between repeated inputs when holding stick
last_analog_vertical_time = 0.0  # Track timing for vertical stick movement
last_analog_horizontal_time = 0.0  # Track timing for horizontal stick movement
last_analog_vertical_state = 0  # -1 (up), 0 (neutral), 1 (down)
last_analog_horizontal_state = 0  # -1 (left), 0 (neutral), 1 (right)


def detect_pad_style() -> str:
    # If user picked a style in Settings, prefer that here
    if PAD_STYLE_USER_OVERRIDE in ("xbox", "playstation", "nintendo", "generic"):
        return PAD_STYLE_USER_OVERRIDE
    forced = os.environ.get("BUA_PAD_STYLE", "").strip().lower()
    if forced in ("xbox", "playstation", "nintendo", "generic"):
        return forced
    # Heuristic from connected joystick names
    try:
        if pygame.joystick.get_count() == 0:
            return "keyboard"
        names = []
        for i in range(pygame.joystick.get_count()):
            try:
                js = pygame.joystick.Joystick(i)
                nm = js.get_name() or ""
                names.append(nm.lower())
            except Exception:
                pass
        s = " ".join(names)
        if any(k in s for k in ["sony", "playstation", "dualsense", "dualshock", "ps4", "ps5"]):
            return "playstation"
        if any(k in s for k in ["xbox", "xinput", "microsoft", "360", "one", "series"]):
            return "xbox"
        if any(k in s for k in ["nintendo", "switch", "pro controller"]):
            return "nintendo"
    except Exception:
        pass
    return "keyboard" if pygame.joystick.get_count() == 0 else "xbox"


# Decide pad style (updates dynamically on connect/disconnect)
PAD_STYLE = detect_pad_style()
update_button_mapping()

def input_style_label() -> str:
    """Return a concise label of the current input device.
    - If a gamepad is connected: show its reported device name (first device).
    - If multiple pads: append "+N" for additional devices.
    - If no gamepad: show "Keyboard".
    """
    try:
        count = pygame.joystick.get_count()
        if count <= 0:
            return "Keyboard"
        name = JOYS[0].get_name() if JOYS else "Controller"
        name = name or "Controller"
        if count > 1:
            return f"{name} (+{count-1})"
        return name
    except Exception:
        return "Keyboard"


def process_analog_navigation(events) -> tuple:
    """
    Process analog stick events for navigation (supports arcade cabinets).
    Returns tuple: (vertical_movement, horizontal_movement)
    - vertical_movement: -1 (up), 0 (none), 1 (down)
    - horizontal_movement: -1 (left), 0 (none), 1 (right)

    Uses deadzone and repeat delay to prevent accidental inputs.
    """
    global last_analog_vertical_time, last_analog_horizontal_time
    global last_analog_vertical_state, last_analog_horizontal_state

    vertical = 0
    horizontal = 0
    current_time = pygame.time.get_ticks() / 1000.0

    for e in events:
        if e.type == pygame.JOYAXISMOTION:
            # Axis 0 = Left stick X (horizontal), Axis 1 = Left stick Y (vertical)
            if e.axis == 1:  # Vertical axis (left stick Y)
                if e.value < -ANALOG_DEADZONE:  # Up
                    new_state = -1
                elif e.value > ANALOG_DEADZONE:  # Down
                    new_state = 1
                else:
                    new_state = 0
                    last_analog_vertical_state = 0

                # Only trigger if state changed or enough time passed
                if new_state != 0:
                    if (new_state != last_analog_vertical_state or
                        current_time - last_analog_vertical_time >= ANALOG_REPEAT_DELAY):
                        vertical = new_state
                        last_analog_vertical_time = current_time
                        last_analog_vertical_state = new_state

            elif e.axis == 0:  # Horizontal axis (left stick X)
                if e.value < -ANALOG_DEADZONE:  # Left
                    new_state = -1
                elif e.value > ANALOG_DEADZONE:  # Right
                    new_state = 1
                else:
                    new_state = 0
                    last_analog_horizontal_state = 0

                # Only trigger if state changed or enough time passed
                if new_state != 0:
                    if (new_state != last_analog_horizontal_state or
                        current_time - last_analog_horizontal_time >= ANALOG_REPEAT_DELAY):
                        horizontal = new_state
                        last_analog_horizontal_time = current_time
                        last_analog_horizontal_state = new_state

    return (vertical, horizontal)


def draw_text(surf, text, font, color, pos):
    img = font.render(text, True, color)
    surf.blit(img, pos)


def split_long_word(word: str, width: int, font) -> List[str]:
    """Pieces of a word too wide for one line (a path, a URL), split after a
    slash where possible, else wherever the line is full."""
    pieces = []
    while word and font.size(word)[0] > width:
        cut = 1
        while cut < len(word) and font.size(word[:cut + 1])[0] <= width:
            cut += 1
        slash = word.rfind("/", 0, cut)
        if slash > 0:
            cut = slash + 1
        pieces.append(word[:cut])
        word = word[cut:]
    if word:
        pieces.append(word)
    return pieces


def wrap(text: str, width: int, font) -> List[str]:
    words = text.split()
    lines, line = [], ""
    for w in words:
        test = (line + " " + w).strip()
        if font.size(test)[0] <= width:
            line = test
        else:
            if line:
                lines.append(line)
            pieces = split_long_word(w, width, font)
            lines.extend(pieces[:-1])
            line = pieces[-1] if pieces else ""
    if line:
        lines.append(line)
    return lines


ICON_RENDER_CACHE: Dict[tuple, pygame.Surface] = {}


def _scale_and_style_icon(icon: pygame.Surface, w: int, h: int) -> pygame.Surface:
    """Scale icon and optionally invert colors for visibility.
    Uses cache keyed by (id(icon), w, h, mode).
    Control with env var BUA_ICON_INVERT: '0' (off), '1' (force), 'auto' (default).
    """
    mode = (os.environ.get("BUA_ICON_INVERT", "auto") or "auto").lower()
    key = (id(icon), w, h, mode)
    cached = ICON_RENDER_CACHE.get(key)
    if cached is not None:
        return cached
    try:
        scaled = pygame.transform.smoothscale(icon, (w, h))
    except Exception:
        scaled = pygame.transform.scale(icon, (w, h))

    def avg_luma(s: pygame.Surface) -> float:
        # Sample every 2px to keep it fast and skip transparent pixels
        w_, h_ = s.get_size()
        total = 0
        count = 0
        for yy in range(0, h_, 2):
            for xx in range(0, w_, 2):
                r, g, b, a = s.get_at((xx, yy))
                if a < 10:
                    continue
                total += 0.2126 * r + 0.7152 * g + 0.0722 * b
                count += 1
        return (total / max(1, count)) if count else 255.0

    def invert_inplace(s: pygame.Surface) -> None:
        w_, h_ = s.get_size()
        s.lock()
        try:
            for yy in range(h_):
                for xx in range(w_):
                    r, g, b, a = s.get_at((xx, yy))
                    if a == 0:
                        continue
                    s.set_at((xx, yy), (255 - r, 255 - g, 255 - b, a))
        finally:
            s.unlock()

    if mode == "1" or mode == "true" or mode == "on":
        out = scaled.copy()
        invert_inplace(out)
        ICON_RENDER_CACHE[key] = out
        return out
    if mode == "auto":
        l = avg_luma(scaled)
        # If icon is dark (low luma), invert to brighten on dark background
        if l < 90.0:
            out = scaled.copy()
            invert_inplace(out)
            ICON_RENDER_CACHE[key] = out
            return out
    ICON_RENDER_CACHE[key] = scaled
    return scaled


def draw_hints_line(surf, hint_text: str, font, color, pos, sep_text: str = " | "):
    """Draw a hint line, replacing A/B/X/Y with icons when available.
    Accepts separators '|' or ',' and segments like 'A=toggle'.
    Returns the x where the line ends.
    """
    x, y = pos
    segments = [s.strip() for s in re.split(r"[|,]", hint_text) if s.strip()]
    # Layout tuning
    icon_label_gap = 8  # px between icon/keycap and label
    segment_gap_extra = 4  # extra px after separator
    for i, seg in enumerate(segments):
        if "=" in seg:
            key, label = seg.split("=", 1)
            key = key.strip().upper()
 
            raw_label = label.strip()
 
            def capfirst(s: str) -> str:
 
                return s[:1].upper() + s[1:] if s else s
 
            label = capfirst(raw_label)
            # Remap logical key to current controller style
            mapped = STYLE_ICON_MAP.get(PAD_STYLE, STYLE_ICON_MAP["generic"]).get(key, key)
            if key == "START":
                mapped = "START"
            icon = BUTTON_ICONS.get(mapped) or BUTTON_ICONS.get(key)
            # Keyboard style: draw keycaps instead of icons
            if PAD_STYLE == "keyboard":
                kb = KEYBOARD_HINT_MAP.get(key) or KEYBOARD_HINT_MAP.get(mapped)
                if kb:
                    # Support combos like Ctrl+A
                    tokens = [t.strip() for t in kb.split("+")]
                    for t_i, tok in enumerate(tokens):
                        # draw keycap
                        pad_x = 6
                        pad_y = 2
                        txt_img = font.render(tok, True, (30, 34, 42))  # dark on the light keycap
                        kw, kh = txt_img.get_width() + pad_x*2, txt_img.get_height() + pad_y*2
                        rect = pygame.Rect(x, y + (font.get_height() - kh)//2, kw, kh)
                        pygame.draw.rect(surf, (240, 243, 248), rect, border_radius=6)
                        pygame.draw.rect(surf, (120, 130, 150), rect, width=2, border_radius=6)
                        surf.blit(txt_img, (rect.x + pad_x, rect.y + pad_y))
                        x += kw
                        if t_i < len(tokens) - 1:
                            plus_img = font.render("+", True, color)
                            surf.blit(plus_img, (x + 4, y))
                            x += plus_img.get_width() + 8
                    if label:
                        # small gap before label text
                        x += icon_label_gap
                        img = font.render(label, True, color)
                        surf.blit(img, (x, y))
                        x += img.get_width()
                    # done with this segment — draw separator here to keep spacing
                    if i < len(segments) - 1:
                        sep_img = font.render(sep_text, True, color)
                        surf.blit(sep_img, (x, y))
                        x += sep_img.get_width() + segment_gap_extra
                    continue
                # If no kb mapping, fall back to icon/text below
            combo = [BUTTON_ICONS.get(part.strip()) for part in key.split("+")] if "+" in key else []
            if combo and all(c is not None for c in combo):
                h = max(16, int(font.get_height() * 0.9))
                for c_i, c_icon in enumerate(combo):
                    w = max(1, int(c_icon.get_width() * (h / (c_icon.get_height() or 1))))
                    surf.blit(_scale_and_style_icon(c_icon, w, h), (x, y - (h - font.get_height()) // 2))
                    x += w
                    if c_i < len(combo) - 1:
                        plus_img = font.render("+", True, color)
                        surf.blit(plus_img, (x + 4, y))
                        x += plus_img.get_width() + 8
                x += icon_label_gap
                if label:
                    img = font.render(label, True, color)
                    surf.blit(img, (x, y))
                    x += img.get_width()
            elif icon is not None:
                # Preserve aspect ratio: scale by target height and derive width
                h = max(16, int(font.get_height() * 0.9))
                iw, ih = icon.get_width(), icon.get_height() or 1
                w = max(1, int(iw * (h / ih)))
                icon_s = _scale_and_style_icon(icon, w, h)
                surf.blit(icon_s, (x, y - (h - font.get_height()) // 2))
                x += w + icon_label_gap
                if label:
                    img = font.render(label, True, color)
                    surf.blit(img, (x, y))
                    x += img.get_width()
            else:
                txt = f"{key}={label}" if label else key
                img = font.render(txt, True, color)
                surf.blit(img, (x, y))
                x += img.get_width()
        else:
            img = font.render(seg, True, color)
            surf.blit(img, (x, y))
            x += img.get_width()
        if i < len(segments) - 1:
            sep_img = font.render(sep_text, True, color)
            surf.blit(sep_img, (x, y))
            x += sep_img.get_width() + segment_gap_extra
    return x

def draw_hints_block_right(surf, hint_text: str, font, color, pos, line_gap: int = 6):
    """Draw hints one per line, right-aligned to pos.x.
    Supports the same syntax as draw_hints_line for segments: 'A=Action | B=Back'.
    """
    rx, y = pos
    segments = [s.strip() for s in re.split(r"[|,]", hint_text) if s.strip()]

    def measure_and_draw(seg: str, draw: bool, y_draw: int) -> int:
        x_local = 0
        # Copy of single-segment rendering from draw_hints_line
        if "=" in seg:
            key, label = seg.split("=", 1)
            key = key.strip().upper()
            raw_label = label.strip()
            def capfirst(s: str) -> str:
                return s[:1].upper() + s[1:] if s else s
            label = capfirst(raw_label)
            mapped = STYLE_ICON_MAP.get(PAD_STYLE, STYLE_ICON_MAP["generic"]).get(key, key)
            if key == "START":
                mapped = "START"
            icon = BUTTON_ICONS.get(mapped) or BUTTON_ICONS.get(key)
            if PAD_STYLE == "keyboard":
                kb = KEYBOARD_HINT_MAP.get(key) or KEYBOARD_HINT_MAP.get(mapped)
                if kb:
                    tokens = [t.strip() for t in kb.split("+")]
                    for t_i, tok in enumerate(tokens):
                        txt_img = font.render(tok, True, (30, 34, 42))  # dark on the light keycap
                        kw, kh = txt_img.get_width() + 12, txt_img.get_height() + 4
                        if draw:
                            rect = pygame.Rect(rx - (kw + x_local), y_draw + (font.get_height() - kh)//2, kw, kh)
                            pygame.draw.rect(surf, (240,243,248), rect, border_radius=6)
                            pygame.draw.rect(surf, (120,130,150), rect, width=2, border_radius=6)
                            surf.blit(txt_img, (rect.x + 6, rect.y + 2))
                        x_local += kw
                        if t_i < len(tokens) - 1:
                            plus_img = font.render("+", True, color)
                            if draw:
                                surf.blit(plus_img, (rx - (x_local + plus_img.get_width() + 8), y_draw))
                            x_local += plus_img.get_width() + 8
                    if label:
                        img = font.render(label, True, color)
                        if draw:
                            surf.blit(img, (rx - (x_local + 8 + img.get_width()), y_draw))
                        x_local += 8 + img.get_width()
                    return x_local
            if icon is not None:
                h = max(16, int(font.get_height() * 0.9))
                iw, ih = icon.get_width(), icon.get_height() or 1
                w = max(1, int(iw * (h / ih)))
                if draw:
                    icon_s = _scale_and_style_icon(icon, w, h)
                    surf.blit(icon_s, (rx - (x_local + w), y_draw - (h - font.get_height()) // 2))
                x_local += w + 8
                if label:
                    img = font.render(label, True, color)
                    if draw:
                        surf.blit(img, (rx - (x_local + img.get_width()), y_draw))
                    x_local += img.get_width()
                return x_local
            # fallback text
            txt = f"{key}={label}" if label else key
            img = font.render(txt, True, color)
            if draw:
                surf.blit(img, (rx - (x_local + img.get_width()), y_draw))
            x_local += img.get_width()
            return x_local
        else:
            img = font.render(seg, True, color)
            if draw:
                surf.blit(img, (rx - img.get_width(), y_draw))
            return img.get_width()

    y_cursor = y
    for seg in segments:
        w = measure_and_draw(seg, False, y_cursor)
        measure_and_draw(seg, True, y_cursor)
        y_cursor += font.get_height() + line_gap


def draw_persistent_hints(surf) -> None:
    """Draw persistent hints - currently disabled as hints are shown inline on each screen."""
    pass

# ------------------------------
# Console-style UI components
# ------------------------------

# Home tile icons by English category name
HOME_ICONS = {
    "Games": "games",
    "Windows Freeware": "windows",
    "Game Utilities": "toolbox",
    "System Utilities": "monitor",
    "Developer Tools": "code",
    "Docker Menu": "docker",
}


def fit_text(text: str, font, max_w: int) -> str:
    """Shorten text with an ellipsis so it fits in max_w pixels."""
    if font.size(text)[0] <= max_w:
        return text
    while text and font.size(text + "...")[0] > max_w:
        text = text[:-1]
    return text.rstrip() + "..."


def _badge_palette(n: int = 11):
    """n hues around the colour wheel, ordered so each step jumps 2/11 of the
    way round. Tiles side by side (index +1) and stacked in a grid 2, 3 or 4
    wide (index +2/+3/+4) are always at least 65 degrees of hue apart."""
    import colorsys
    out = []
    for k in range(n):
        hue = ((k * 2) % n) / n
        r, g, b = colorsys.hsv_to_rgb(hue, 0.58, 0.80)
        out.append((int(r * 255), int(g * 255), int(b * 255)))
    return out


BADGE_COLORS = _badge_palette()


def monogram_color(name: str):
    # Colour by the app's place in its (sorted) category grid, so neighbours differ.
    for apps in CATEGORIES.values():
        if name in apps:
            return BADGE_COLORS[sorted(apps).index(name) % len(BADGE_COLORS)]
    digest = hashlib.md5(name.encode("utf-8")).hexdigest()
    return BADGE_COLORS[int(digest, 16) % len(BADGE_COLORS)]


def monogram_text(name: str) -> str:
    """Two letters for an app tile: initials, or the start of a one-word name."""
    words = re.findall(r"[A-Za-z0-9]+", name)
    if not words:
        return name[:1].upper() or "?"
    if len(words) == 1:
        return words[0][:2].capitalize()
    return (words[0][0] + words[1][0]).upper()


def draw_tile(surf, rect, selected: bool = False, radius: int | None = None, fill=None, accent=None):
    """A raised rounded tile with a soft shadow; selected tiles are lighter and outlined."""
    radius = S(14) if radius is None else radius
    shadow = pygame.Surface(rect.size, pygame.SRCALPHA)
    pygame.draw.rect(shadow, (0, 0, 0, 110), shadow.get_rect(), border_radius=radius)
    surf.blit(shadow, rect.move(0, S(5)))
    base = fill or (CARD_HI if selected else CARD)
    if selected and fill is None:
        top = tuple(min(255, int(c * 0.6 + a * 0.4)) for c, a in zip(base, accent or ACCENT))
    else:
        top = tuple(min(255, int(c * 0.78 + a * 0.22) + 10) for c, a in zip(base, accent or ACCENT))
    surf.blit(gradient_rect(rect.size, top, base, radius), rect.topleft)
    if selected:
        pygame.draw.rect(surf, accent or ACCENT, rect, width=max(2, S(3)), border_radius=radius)


_GRADIENT_CACHE: Dict[tuple, "pygame.Surface"] = {}


def gradient_rect(size, top, bottom, radius: int, diagonal: bool = False):
    """A rounded rectangle filled with a vertical (or diagonal) gradient, cached."""
    key = (tuple(size), tuple(top), tuple(bottom), radius, diagonal)
    img = _GRADIENT_CACHE.get(key)
    if img is None:
        w, h = max(1, size[0]), max(1, size[1])
        grad = pygame.Surface((2, 2) if diagonal else (1, 2), pygame.SRCALPHA)
        if diagonal:
            mid = tuple((a + b) // 2 for a, b in zip(top, bottom))
            grad.set_at((0, 0), (*top, 255)); grad.set_at((1, 0), (*mid, 255))
            grad.set_at((0, 1), (*mid, 255)); grad.set_at((1, 1), (*bottom, 255))
        else:
            grad.set_at((0, 0), (*top, 255)); grad.set_at((0, 1), (*bottom, 255))
        img = pygame.transform.smoothscale(grad, (w, h))
        mask = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(mask, (255, 255, 255, 255), mask.get_rect(), border_radius=radius)
        img.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        if len(_GRADIENT_CACHE) > 256:
            _GRADIENT_CACHE.clear()
        _GRADIENT_CACHE[key] = img
    return img


# Icon shown on an app's badge, by its first category
CATEGORY_BADGE_ICONS = {
    "Games": "games",
    "Windows Freeware": "windows",
    "Game Utilities": "toolbox",
    "System Utilities": "monitor",
    "Developer Tools": "code",
    "Docker Menu": "docker",
}


def app_badge_icon(name: str) -> str:
    for cat, apps in CATEGORIES.items():
        if name in apps and cat in CATEGORY_BADGE_ICONS:
            return CATEGORY_BADGE_ICONS[cat]
    return "star"


_GLOSS_CACHE: Dict[tuple, "pygame.Surface"] = {}


def badge_gloss(size, radius: int):
    """A white sheen that fades smoothly from the top edge to nothing, cached."""
    key = (tuple(size), radius)
    img = _GLOSS_CACHE.get(key)
    if img is None:
        w, h = max(1, size[0]), max(1, size[1])
        grad = pygame.Surface((1, 3), pygame.SRCALPHA)
        grad.set_at((0, 0), (255, 255, 255, 48))
        grad.set_at((0, 1), (255, 255, 255, 10))
        grad.set_at((0, 2), (255, 255, 255, 0))
        img = pygame.transform.smoothscale(grad, (w, h))
        mask = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(mask, (255, 255, 255, 255), mask.get_rect(), border_radius=radius)
        img.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        if len(_GLOSS_CACHE) > 64:
            _GLOSS_CACHE.clear()
        _GLOSS_CACHE[key] = img
    return img


def draw_monogram(surf, rect, name: str, font):
    """An app with no logo yet: a glossy gradient badge with its two letters
    large in the middle and a small category icon in the corner."""
    color = monogram_color(name)
    light = tuple(min(255, int(c + (255 - c) * 0.30)) for c in color)
    dark = tuple(int(c * 0.55) for c in color)
    radius = max(4, rect.w // 5)
    surf.blit(gradient_rect(rect.size, light, dark, radius, diagonal=True), rect.topleft)
    surf.blit(badge_gloss(rect.size, radius), rect.topleft)
    letters = monogram_text(name).upper()
    img = font.render(letters, True, (255, 255, 255))
    max_w = int(rect.w * 0.70)
    if img.get_width() > max_w:
        img = pygame.transform.smoothscale(
            img, (max_w, max(1, int(img.get_height() * max_w / img.get_width()))))
    center = (rect.centerx, rect.centery + rect.h // 20)
    shadow = pygame.transform.smoothscale(font.render(letters, True, (0, 0, 0)), img.get_size())
    shadow.set_alpha(70)
    off = max(1, rect.h // 40)
    surf.blit(shadow, shadow.get_rect(center=(center[0], center[1] + off)))
    surf.blit(img, img.get_rect(center=center))
    if rect.h >= S(56):
        icon_size = max(S(12), int(rect.h * 0.20))
        inset = max(S(6), rect.h // 9)
        icon_color = tuple(int(c * 0.25 + 255 * 0.75) for c in color)
        draw_icon(surf, app_badge_icon(name),
                  (rect.left + inset + icon_size // 2, rect.top + inset + icon_size // 2),
                  icon_size, icon_color)


# ------------------------------
# App logos
# ------------------------------
# BUA finds each app's logo: the one the app list names ("logo"), else an
# image its installer downloads, else the best-named image in its folder of
# the repo. Logos download in the
# background and are kept in LOGO_DIR; until one arrives, the app shows its
# monogram.

LOGO_DIR = "/userdata/system/add-ons/bua_logos"
LOGO_INDEX_FILE = os.path.join(LOGO_DIR, "index.json")
# Every image in the BUA repo with its git hash, written to main by a
# workflow (.github/workflows/repo-images.yml). Read once per run, instead of
# asking the GitHub API for the repo's file list, and used to notice a saved
# logo that has changed in the repo (its hash changes).
REPO_IMAGES_URL = f"{BUA_BASE_URL}/app/repo-images.json"
# A logo from outside the BUA repo can't be checked for changes: it is
# downloaded again after a week
LOGO_EXTERNAL_MAX_AGE = 7 * 24 * 3600
# Images that are not logos: key maps, controller pictures, backgrounds
LOGO_SKIP = re.compile(r"(key|joy|acima|abaixo|direita|esquerda|button|screenshot|controller|wallpaper|background|splash)", re.I)

_logo_lock = threading.Lock()
_logo_index: Dict[str, str] = {}      # app -> logo file, or "" when none was found
_logo_meta: Dict[str, dict] = {}      # app -> {"url", "sha", "time"} of its saved logo
_logo_loaded = False
_logo_checked = False                 # saved logos checked against the repo this run
_logo_pending: List[str] = []
_logo_requested: set = set()
_logo_surfaces: Dict[tuple, pygame.Surface | None] = {}
_repo_image_list: Dict[str, str] | None = None   # repo path -> git hash, once per run
_logo_thread: threading.Thread | None = None


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _load_logo_index():
    """Saved logos. Only logos found and still on disk are kept: "no logo" is
    never saved, so a logo added to the repo shows up the next time BUA
    starts. Logos from the repo are checked against its image list each run
    (_check_saved_logos); others are kept for a week."""
    global _logo_loaded
    _logo_loaded = True
    try:
        with open(LOGO_INDEX_FILE, encoding="utf-8") as f:
            data = json.load(f)
        if data.get("schema") != 2:
            return  # an older index has no hashes: look every logo up again once
        now = time.time()
        for app, entry in data.get("apps", {}).items():
            if not isinstance(entry, dict):
                continue
            path = entry.get("file")
            if not path or not os.path.exists(path):
                continue
            if not entry.get("sha") and now - (entry.get("time") or 0) >= LOGO_EXTERNAL_MAX_AGE:
                continue
            _logo_index[app] = path
            _logo_meta[app] = {k: entry.get(k) for k in ("url", "sha", "time")}
    except Exception:
        pass


def _save_logo_index():
    try:
        os.makedirs(LOGO_DIR, exist_ok=True)
        with _logo_lock:
            data = {"schema": 2,
                    "apps": {k: dict(_logo_meta.get(k, {}), file=v)
                             for k, v in _logo_index.items() if v}}
        tmp = LOGO_INDEX_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, LOGO_INDEX_FILE)
    except Exception as e:
        print(f"[BUA] Could not save logo index: {e}")


def _app_folder(app: str) -> str | None:
    m = re.search(r"batocera-unofficial-addons/(?:raw/refs/heads/main|raw/main|refs/heads/main|main)/([^/\s]+)/", APPS.get(app, ""))
    return m.group(1) if m else None


def _script_slug(app: str) -> str:
    """The installer script's name, e.g. "dka" for .../windows/dka.sh."""
    m = re.search(r"/([^/\s]+)\.sh\b", APPS.get(app, ""))
    return _slug(m.group(1)) if m else ""


def _skip_image(name: str) -> bool:
    """Key maps, controller pictures, backgrounds... A name with "logo" in it
    is still a logo ("Stremio-logo-dark-background.png")."""
    return bool(LOGO_SKIP.search(name)) and "logo" not in name.lower()


def _image_core(name: str) -> str:
    """A file name without its extension and the words logo/icon/thumb/marquee."""
    return re.sub(r"(logo|icon|thumb|marquee)", "", _slug(name.rsplit(".", 1)[0]))


def _image_named(name: str, app: str) -> bool:
    """Whether an image file is named after the app, or after its installer
    script (windows/extra/dka.png for windows/dka.sh)."""
    core, app_slug, script = _image_core(name), _slug(app), _script_slug(app)
    if len(core) < 3:
        return False
    return core in app_slug or app_slug in core or (len(script) >= 3 and core == script)


def _logo_score(path: str) -> int:
    """How much an image path looks like a logo; 0 means not at all."""
    low = path.lower()
    return 3 if "logo" in low else 2 if "icon" in low else 1 if "thumb" in low else 0


def _listed_logo_url(app: str) -> str | None:
    """The logo the app list names for the app, if any."""
    return LOGO_URLS.get(app)


_installer_sources: Dict[str, str] = {}


def _installer_logo_url(app: str, last_resort: bool = False) -> str | None:
    """The logo or icon image the app's installer downloads, if it names one.
    An image named neither logo/icon/thumb nor after the app (often a
    screenshot) is only returned as a last resort, after the repo folder."""
    m = re.search(r"https?://\S+?\.sh\b", APPS.get(app, ""))
    if not m:
        return None
    if m.group(0) not in _installer_sources:
        _installer_sources[m.group(0)] = fetch_url_with_retry(
            m.group(0), {"User-Agent": "BUA"}, timeout=8, retries=1).decode("utf-8", "replace")
    src = _installer_sources[m.group(0)]
    # Fill in shell variables such as ${APPNAME,,} from the script's own assignments
    shell_vars = dict(re.findall(r'^\s*([A-Za-z_]\w*)="?([^"\s$]+)"?\s*$', src, re.M))

    def expand(url: str) -> str:
        url = re.sub(r"\$\{(\w+),,\}", lambda v: shell_vars.get(v.group(1), "$").lower(), url)
        return re.sub(r"\$\{(\w+)\}|\$(\w+)", lambda v: shell_vars.get(v.group(1) or v.group(2), "$"), url)

    best, best_rank = None, None
    for url in re.findall(r"https?://[^\s\"'<>()]+?\.(?:png|jpe?g)\b", src, re.I):
        url = expand(url)
        if "$" in url:
            continue
        # A GitHub page link (/blob/) to the file itself (/raw/)
        url = re.sub(r"^(https?://github\.com/[^/]+/[^/]+)/blob/", r"\1/raw/", url)
        path = urllib.parse.urlparse(url).path
        name = urllib.parse.unquote(path.rsplit("/", 1)[-1])
        if _skip_image(name):
            continue
        if LOGO_SKIP.search(name):
            rank = (0, False)  # a logo on a background or the like: last resort
        else:
            rank = (_logo_score(path.replace("batocera-unofficial-addons", "")), _image_named(name, app))
        if best_rank is None or rank > best_rank:
            best, best_rank = url, rank
    if best_rank is None or (best_rank == (0, False) and not last_resort):
        return None
    return best


def _repo_image_hashes() -> Dict[str, str]:
    """Every image in the BUA repo with its git hash (app/repo-images.json on
    main), downloaded once per run. Raises when it can't be downloaded."""
    global _repo_image_list
    if _repo_image_list is None:
        data = json.loads(fetch_url_with_retry(
            REPO_IMAGES_URL, {"User-Agent": "BUA", "Cache-Control": "no-cache"}, timeout=10))
        images = data.get("images") if isinstance(data, dict) else None
        if not isinstance(images, dict):
            raise ValueError("repo-images.json has no image list")
        _repo_image_list = {str(p): str(h) for p, h in images.items()}
    return _repo_image_list


def _repo_images() -> List[str]:
    """Paths of every PNG/JPEG in the repo."""
    return [p for p in _repo_image_hashes() if re.search(r"\.(png|jpe?g)$", p, re.I)]


_REPO_FILE_URL = re.compile(
    r"^https://(?:raw\.githubusercontent\.com/batocera-unofficial-addons/batocera-unofficial-addons"
    r"|github\.com/batocera-unofficial-addons/batocera-unofficial-addons/raw)"
    r"/(?:refs/heads/)?main/([^?#]+)")


def _repo_path(url: str) -> str | None:
    """The repo path of a file URL on BUA's main branch, else None."""
    m = _REPO_FILE_URL.match(url or "")
    return urllib.parse.unquote(m.group(1)) if m else None


def _logo_hash(url: str) -> str | None:
    """The repo's git hash for a logo URL on BUA's main branch; None for
    logos from elsewhere, or when the image list can't be downloaded."""
    path = _repo_path(url)
    if not path:
        return None
    try:
        return _repo_image_hashes().get(path)
    except Exception:
        return None


def _check_saved_logos():
    """Forget saved logos from the repo whose image has changed or gone since
    they were downloaded, so they are downloaded again. Without the image
    list (offline) the saved logos are kept."""
    try:
        hashes = _repo_image_hashes()
    except Exception as e:
        print(f"[BUA] Could not check saved logos: {e}")
        return
    changed = []
    with _logo_lock:
        for app, meta in list(_logo_meta.items()):
            path = _repo_path(meta.get("url") or "")
            if path and hashes.get(path) != meta.get("sha"):
                changed.append(app)
                _logo_index.pop(app, None)
                _logo_meta.pop(app, None)
                _logo_requested.discard(app)
    if changed:
        print(f"[BUA] Logos changed in the repo, downloading again: {', '.join(changed)}")
        _save_logo_index()


def _repo_logo_url(app: str) -> str | None:
    """The best-named image in the app's folder. In a folder several apps
    share, the file name must also match the app's name."""
    folder = _app_folder(app)
    if not folder:
        return None
    shared = sum(1 for k in APPS if _app_folder(k) == folder) > 1
    best, best_score = None, 0
    for path in _repo_images():
        if not path.startswith(folder + "/"):
            continue
        name = path.rsplit("/", 1)[-1]
        base = name.rsplit(".", 1)[0]
        if _skip_image(base):
            continue
        named = _image_named(name, app)
        # A plain logo.png / icon.png is the folder's own, fine for all its apps
        generic = _image_core(name) == ""
        if shared and not (named or generic):
            continue
        score = 4 * named + _logo_score(base) + ("/extra/" in path) - ("marquee" in base.lower())
        if score > best_score:
            best, best_score = path, score
    return f"{BUA_BASE_URL}/{urllib.parse.quote(best)}" if best else None


def _download_logo(url: str) -> str:
    data = fetch_url_with_retry(url, {"User-Agent": "BUA"}, timeout=10, retries=0)
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        ext = ".png"
    elif data[:3] == b"\xff\xd8\xff":
        ext = ".jpg"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        ext = ".webp"
    elif data[:4] == b"GIF8":
        ext = ".gif"
    else:
        return ""
    os.makedirs(LOGO_DIR, exist_ok=True)
    path = os.path.join(LOGO_DIR, hashlib.md5(url.encode("utf-8")).hexdigest() + ext)
    with open(path, "wb") as f:
        f.write(data)
    return path


def _find_logo(app: str) -> Tuple[str, str | None]:
    """Download the app's logo and return its file and URL, or ("", None)
    when there is none.
    A logo the app list or installer names that turns out missing or not an
    image falls back to the next way of finding one. If one failed to
    download and nothing else turned up, this raises instead of returning "",
    so the app is looked up again next time rather than remembered as having
    no logo (a file just added can 404 for a while)."""
    failed = None
    for finder in (_listed_logo_url, _installer_logo_url, _repo_logo_url,
                   lambda a: _installer_logo_url(a, last_resort=True)):
        url = finder(app)
        if not url:
            continue
        try:
            path = _download_logo(url)
        except urllib.error.HTTPError as e:
            path, failed = "", e
        if path:
            return path, url
    if failed is not None:
        raise failed
    return "", None


def _logo_worker():
    global _logo_checked
    if not _logo_checked:
        _logo_checked = True
        _check_saved_logos()
    while True:
        with _logo_lock:
            # Newest request first: that's what is on screen now
            app = _logo_pending.pop() if _logo_pending else None
        if app is None:
            return
        try:
            path, url = _find_logo(app)
        except Exception as e:
            # Probably offline: guess again next time BUA starts
            print(f"[BUA] No logo for {app} yet: {e}")
            continue
        meta = {"url": url, "sha": _logo_hash(url), "time": time.time()} if path else None
        with _logo_lock:
            _logo_index[app] = path
            if meta:
                _logo_meta[app] = meta
        if path:
            _save_logo_index()


def app_logo(app: str, box: Tuple[int, int]):
    """The app's logo scaled to fit a box (w, h), or None while it is
    unknown, downloading, or missing."""
    global _logo_thread
    if not _logo_loaded:
        _load_logo_index()
    path = _logo_index.get(app)
    wanted = path is None and app not in _logo_requested
    if wanted:
        _logo_requested.add(app)
        with _logo_lock:
            _logo_pending.append(app)
    # The worker also checks saved logos against the repo, once per run
    if (wanted or not _logo_checked) and (_logo_thread is None or not _logo_thread.is_alive()):
        _logo_thread = threading.Thread(target=_logo_worker, daemon=True)
        _logo_thread.start()
    if not path:
        return None
    # The hash is in the key: a logo downloaded again into the same file
    # after a change in the repo is loaded again
    key = (app, path, (_logo_meta.get(app) or {}).get("sha"), box)
    if key not in _logo_surfaces:
        try:
            img = pygame.image.load(path).convert_alpha()
            scale = min(box[0] / img.get_width(), box[1] / img.get_height())
            _logo_surfaces[key] = pygame.transform.smoothscale(
                img, (max(1, int(img.get_width() * scale)), max(1, int(img.get_height() * scale))))
        except Exception:
            _logo_surfaces[key] = None
    return _logo_surfaces[key]


def draw_app_icon(surf, rect, key: str, font, align_left: bool = False):
    """The app's logo on a dark rounded panel filling rect, or, until a logo
    is found, its monogram as a square (centred, or at the left of rect)."""
    side = min(rect.w, rect.h)
    pad = max(4, side // 10)
    logo = app_logo(key, (rect.w - 2 * pad, rect.h - 2 * pad))
    if logo is None:
        square = pygame.Rect(0, 0, side, side)
        if align_left:
            square.midleft = rect.midleft
        else:
            square.center = rect.center
        draw_monogram(surf, square, key, font)
        return
    pygame.draw.rect(surf, LOGO_PANEL, rect, border_radius=max(4, side // 5))
    surf.blit(logo, logo.get_rect(center=rect.center))


def draw_check_badge(surf, center, radius: int, fill):
    """A filled circle with a tick, for installed or selected apps. White,
    or dark on a light theme's accent."""
    pygame.draw.circle(surf, fill, center, radius)
    cx, cy = center
    w = max(2, radius // 4)
    pts = [(cx - radius * 0.45, cy), (cx - radius * 0.1, cy + radius * 0.35), (cx + radius * 0.5, cy - radius * 0.35)]
    tick = ON_ACCENT if tuple(fill) == tuple(ACCENT) and _luminance(ACCENT) > 0.4 else (255, 255, 255)
    pygame.draw.lines(surf, tick, False, [(int(x), int(y)) for x, y in pts], w)


def draw_cross_badge(surf, center, radius: int, fill):
    """A filled circle with a white cross, for failed installs."""
    pygame.draw.circle(surf, fill, center, radius)
    cx, cy = center
    a = int(radius * 0.4)
    w = max(2, radius // 4)
    pygame.draw.line(surf, (255, 255, 255), (cx - a, cy - a), (cx + a, cy + a), w)
    pygame.draw.line(surf, (255, 255, 255), (cx + a, cy - a), (cx - a, cy + a), w)


def draw_spinner(surf, center, radius: int, color):
    """A rotating arc; call every frame."""
    rect = pygame.Rect(0, 0, 2 * radius, 2 * radius)
    rect.center = center
    angle = (pygame.time.get_ticks() / 1000.0) * 6.0
    pygame.draw.arc(surf, color, rect, angle, angle + 4.2, max(2, radius // 4))


def draw_chip(surf, text: str, font, pos, fg, bg):
    """A small rounded label; returns its rect."""
    img = font.render(text, True, fg)
    rect = pygame.Rect(pos[0], pos[1], img.get_width() + S(20), img.get_height() + S(8))
    pygame.draw.rect(surf, bg, rect, border_radius=rect.h // 2)
    surf.blit(img, (rect.x + S(10), rect.y + S(4)))
    return rect


_ICON_CACHE: Dict[tuple, pygame.Surface] = {}
ICON_SUPERSAMPLE = 4


def draw_icon(surf, kind: str, center, size: int, color):
    """Simple line icons drawn with pygame, so no image files are needed.
    Each is drawn at 4x and scaled down smoothly, so its edges are
    anti-aliased, and kept for reuse."""
    key = (kind, int(size), tuple(color))
    img = _ICON_CACHE.get(key)
    if img is None:
        ss = ICON_SUPERSAMPLE
        big = max(8, int(size * 1.5)) * ss
        canvas = pygame.Surface((big, big), pygame.SRCALPHA)
        _draw_icon_shape(canvas, kind, (big // 2, big // 2), int(size) * ss, color)
        img = pygame.transform.smoothscale(canvas, (big // ss, big // ss))
        if len(_ICON_CACHE) > 512:
            _ICON_CACHE.clear()
        _ICON_CACHE[key] = img
    surf.blit(img, img.get_rect(center=(int(center[0]), int(center[1]))))


def _arc_band(surf, color, center, radius: float, start_deg: float, end_deg: float, width: float,
              round_caps: bool = True):
    """A thick arc as one filled shape (pygame's own thick arc leaves gaps),
    from start_deg to end_deg counter-clockwise, 0 degrees pointing right."""
    cx, cy = center
    steps = max(12, int(abs(end_deg - start_deg) / 4))
    outer, inner = [], []
    for k in range(steps + 1):
        a = math.radians(start_deg + (end_deg - start_deg) * k / steps)
        outer.append((cx + (radius + width / 2) * math.cos(a), cy - (radius + width / 2) * math.sin(a)))
        inner.append((cx + (radius - width / 2) * math.cos(a), cy - (radius - width / 2) * math.sin(a)))
    pygame.draw.polygon(surf, color, outer + inner[::-1])
    if round_caps:
        for deg in (start_deg, end_deg):
            a = math.radians(deg)
            pygame.draw.circle(surf, color, (cx + radius * math.cos(a), cy - radius * math.sin(a)), width / 2)


def _round_line(surf, color, a, b, width: float):
    """A thick line with rounded ends."""
    pygame.draw.line(surf, color, a, b, max(1, int(width)))
    for p in (a, b):
        pygame.draw.circle(surf, color, p, width / 2)


def _poly_line(surf, color, pts, width: float, closed: bool = False):
    """Thick connected lines with rounded joins and ends."""
    seq = list(pts) + [pts[0]] if closed else list(pts)
    for a, b in zip(seq, seq[1:]):
        _round_line(surf, color, a, b, width)


def _draw_icon_shape(surf, kind: str, center, size: int, color):
    cx, cy = center
    half = size / 2
    w = max(2, size // 12)

    def P(x, y):
        return (int(cx + x * half), int(cy + y * half))

    if kind == "games":
        body = pygame.Rect(0, 0, int(size * 0.92), int(size * 0.54))
        body.center = (cx, cy)
        pygame.draw.rect(surf, color, body, width=w, border_radius=int(size * 0.24))
        dx, dy = P(-0.46, 0)
        a = int(size * 0.11)
        pygame.draw.line(surf, color, (dx - a, dy), (dx + a, dy), w)
        pygame.draw.line(surf, color, (dx, dy - a), (dx, dy + a), w)
        for bx, by in ((0.36, -0.08), (0.52, 0.08)):
            pygame.draw.circle(surf, color, P(bx, by), max(2, int(size * 0.055)))
    elif kind == "star":
        pts = []
        for k in range(10):
            r = 0.82 if k % 2 == 0 else 0.36
            a = math.radians(-90 + k * 36)
            pts.append(P(r * math.cos(a), r * math.sin(a) + 0.06))
        pygame.draw.polygon(surf, color, pts, w)
        for q in pts:
            pygame.draw.circle(surf, color, q, max(1, w // 2))
    elif kind == "windows":
        gap = max(2, int(size * 0.07))
        q = int(size * 0.34)
        for ix in (-1, 1):
            for iy in (-1, 1):
                r = pygame.Rect(0, 0, q, q)
                r.center = (cx + ix * (q + gap) // 2, cy + iy * (q + gap) // 2)
                pygame.draw.rect(surf, color, r, border_radius=max(1, int(size * 0.04)))
    elif kind == "toolbox":
        box = pygame.Rect(0, 0, int(size * 0.88), int(size * 0.52))
        box.midbottom = (cx, cy + int(size * 0.34))
        pygame.draw.rect(surf, color, box, width=w, border_radius=int(size * 0.07))
        handle = pygame.Rect(0, 0, int(size * 0.36), int(size * 0.22))
        handle.midbottom = (cx, box.top + w)
        pygame.draw.rect(surf, color, handle, width=w, border_radius=int(size * 0.05))
        mid = box.top + box.h // 3
        pygame.draw.line(surf, color, (box.left, mid), (box.right - 1, mid), w)
    elif kind == "monitor":
        scr = pygame.Rect(0, 0, int(size * 0.9), int(size * 0.58))
        scr.midtop = (cx, cy - int(size * 0.38))
        pygame.draw.rect(surf, color, scr, width=w, border_radius=int(size * 0.06))
        foot = scr.bottom + int(size * 0.16)
        pygame.draw.line(surf, color, (cx, scr.bottom), (cx, foot), w)
        pygame.draw.line(surf, color, (cx - int(size * 0.22), foot), (cx + int(size * 0.22), foot), w)
    elif kind == "code":
        for sign in (-1, 1):
            pygame.draw.lines(surf, color, False, [P(sign * 0.32, -0.34), P(sign * 0.7, 0), P(sign * 0.32, 0.34)], w)
        pygame.draw.line(surf, color, P(0.14, -0.44), P(-0.14, 0.44), w)
    elif kind == "docker":
        q = int(size * 0.24)
        gap = max(2, int(size * 0.06))
        bw = max(2, w - 1)
        for ix in (-1, 0, 1):
            r = pygame.Rect(0, 0, q, q)
            r.center = (cx + ix * (q + gap), cy + (q + gap) // 2)
            pygame.draw.rect(surf, color, r, width=bw, border_radius=max(1, q // 6))
        for ix in (-0.5, 0.5):
            r = pygame.Rect(0, 0, q, q)
            r.center = (int(cx + ix * (q + gap)), cy - (q + gap) // 2)
            pygame.draw.rect(surf, color, r, width=bw, border_radius=max(1, q // 6))
    elif kind == "wine":
        # A labelled bottle tipped up at the top left, pouring a stream
        # straight down into a wine glass at the bottom right
        lw = size * 0.075
        u = size * 0.7                      # the bottle's length
        tilt = math.radians(115)            # neck pointing down-right
        bx, by = cx - size * 0.1, cy - size * 0.21  # the bottle's centre

        def bottle(inset):
            """The bottle's outline, upright and centred on 0, shrunk by inset."""
            nw, bw = 0.095 * u - inset, 0.26 * u - inset
            top, neck_end, body_top = -0.47 * u + inset, -0.2 * u, 0.0
            bottom, rad = 0.47 * u - inset, 0.07 * u
            right = [(nw, top), (nw, neck_end)]
            for i in range(1, 13):          # shoulder: a smooth S from neck to body
                t = i / 12
                right.append((nw + (bw - nw) * t * t * (3 - 2 * t), neck_end + (body_top - neck_end) * t))
            right.append((bw, bottom - rad))
            for i in range(1, 7):           # rounded bottom corner
                a = math.radians(15 * i)
                right.append((bw - rad + rad * math.cos(a), bottom - rad + rad * math.sin(a)))
            return right + [(-x, y) for x, y in reversed(right)]

        def placed(pts):
            c, s = math.cos(tilt), math.sin(tilt)
            return [(bx + x * c - y * s, by + x * s + y * c) for x, y in pts]

        # Filled, then the inset shape cut out: a clean outline with smooth corners
        pygame.draw.polygon(surf, color, placed(bottle(0)))
        pygame.draw.polygon(surf, (0, 0, 0, 0), placed(bottle(lw)))
        label = [(-0.17 * u, 0.1 * u), (0.17 * u, 0.1 * u), (0.17 * u, 0.3 * u), (-0.17 * u, 0.3 * u)]
        pygame.draw.polygon(surf, color, placed(label))
        mouth = placed([(0, -0.47 * u)])[0]
        # The glass: a bowl with wine in its lower half, a stem and a foot
        gx, gy, r = cx + size * 0.25, cy + size * 0.14, size * 0.13
        rim = gy - size * 0.1
        _arc_band(surf, color, (gx, gy), r, 180, 360, lw)
        _round_line(surf, color, (gx - r, gy), (gx - r - size * 0.01, rim), lw)
        _round_line(surf, color, (gx + r, gy), (gx + r + size * 0.01, rim), lw)
        pygame.draw.polygon(surf, color, [
            (gx + (r - lw / 2) * math.cos(math.radians(a)), gy + size * 0.01 - (r - lw / 2) * math.sin(math.radians(a)))
            for a in range(180, 361, 6)])
        _round_line(surf, color, (gx, gy + r), (gx, cy + size * 0.42), lw)
        _round_line(surf, color, (gx - size * 0.11, cy + size * 0.44), (gx + size * 0.11, cy + size * 0.44), lw)
        # The pour
        x = mouth[0] + size * 0.015
        _round_line(surf, color, (x, mouth[1] + size * 0.08), (x, gy - size * 0.03), lw * 0.7)
    elif kind == "update":
        # A circular arrow: an open ring with its head pointing into the gap
        rad = size * 0.34
        lw = size * 0.1
        head = 35  # degrees: where the arrowhead sits (upper right)
        _arc_band(surf, color, (cx, cy), rad, head + 12, head + 300, lw)
        th = math.radians(head)
        px, py = cx + rad * math.cos(th), cy - rad * math.sin(th)
        tx, ty = math.sin(th), math.cos(th)    # clockwise along the ring
        nx, ny = math.cos(th), -math.sin(th)   # outwards
        hl, hw = size * 0.2, size * 0.17
        pygame.draw.polygon(surf, color, [
            (px + tx * hl * 0.55, py + ty * hl * 0.55),
            (px - tx * hl * 0.45 + nx * hw, py - ty * hl * 0.45 + ny * hw),
            (px - tx * hl * 0.45 - nx * hw, py - ty * hl * 0.45 - ny * hw),
        ])
    elif kind == "gear":
        # Settings as three sliders, each knob at a different place
        lw = size * 0.09
        r = size * 0.095
        x0, x1 = cx - size * 0.38, cx + size * 0.38
        for dy, knob in ((-0.3, 0.18), (0.0, -0.2), (0.3, 0.06)):
            y = cy + dy * size
            kx = cx + knob * size
            _round_line(surf, color, (x0, y), (kx - r - lw * 0.6, y), lw)
            _round_line(surf, color, (kx + r + lw * 0.6, y), (x1, y), lw)
            _arc_band(surf, color, (kx, y), r, 0, 360, lw, round_caps=False)
    elif kind == "doctor":
        # A heart with a pulse line through it
        lw = size * 0.085
        sc = size * 0.028
        heart = []
        for k in range(90):
            t = 2 * math.pi * k / 90
            x = 16 * math.sin(t) ** 3
            y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
            heart.append((cx + x * sc, cy - y * sc - size * 0.04))
        _poly_line(surf, color, heart, lw, closed=True)
        pulse = [(-0.5, 0), (-0.2, 0), (-0.09, -0.22), (0.05, 0.2), (0.15, -0.06), (0.2, 0), (0.5, 0)]
        pulse = [(cx + x * size, cy + size * 0.02 + y * size) for x, y in pulse]
        # Clear a gap around the pulse line where it crosses the heart
        # (this draws on draw_icon's own transparent canvas)
        _poly_line(surf, (0, 0, 0, 0), pulse, lw * 2.6)
        _poly_line(surf, color, pulse, lw)
    elif kind == "power":
        # The power symbol: a ring open at the top, and a stem through the gap
        lw = size * 0.1
        _arc_band(surf, color, (cx, cy + size * 0.04), size * 0.36, 125, 415, lw)
        _round_line(surf, color, (cx, cy - size * 0.44), (cx, cy - size * 0.02), lw)
    elif kind == "globe":
        radius = int(size * 0.42)
        pygame.draw.circle(surf, color, (cx, cy), radius, w)
        meridian = pygame.Rect(0, 0, radius, 2 * radius)
        meridian.center = (cx, cy)
        pygame.draw.ellipse(surf, color, meridian, w)
        pygame.draw.line(surf, color, (cx - radius, cy), (cx + radius, cy), w)
    elif kind == "trash":
        can = pygame.Rect(0, 0, int(size * 0.56), int(size * 0.62))
        can.midtop = (cx, cy - int(size * 0.24))
        pygame.draw.rect(surf, color, can, width=w, border_radius=int(size * 0.06))
        lid_y = can.top - int(size * 0.06)
        pygame.draw.line(surf, color, (cx - int(size * 0.4), lid_y), (cx + int(size * 0.4), lid_y), w)
        knob_y = lid_y - int(size * 0.1)
        pygame.draw.line(surf, color, (cx - int(size * 0.1), knob_y), (cx + int(size * 0.1), knob_y), w)
        for dx in (-0.12, 0.12):
            px = cx + int(size * dx)
            pygame.draw.line(surf, color, (px, can.top + int(size * 0.12)), (px, can.bottom - int(size * 0.12)), w)
    elif kind == "search":
        radius = int(size * 0.3)
        lens = (int(cx - size * 0.1), int(cy - size * 0.1))
        pygame.draw.circle(surf, color, lens, radius, w)
        pygame.draw.line(surf, color, (lens[0] + radius * 0.72, lens[1] + radius * 0.72), P(0.46, 0.46), w + 1)
    elif kind == "backspace":
        body = [P(-0.62, 0), P(-0.24, -0.4), P(0.6, -0.4), P(0.6, 0.4), P(-0.24, 0.4)]
        pygame.draw.polygon(surf, color, body, w)
        pygame.draw.line(surf, color, P(-0.02, -0.16), P(0.32, 0.16), w)
        pygame.draw.line(surf, color, P(-0.02, 0.16), P(0.32, -0.16), w)
    else:
        pygame.draw.circle(surf, color, (cx, cy), int(size * 0.35), w)


def draw_footer(surf, hints: str, status: str = "") -> int:
    """Bottom button bar: status text on the left, button hints on the right.
    Returns the bar height."""
    h = S(54)
    bar = pygame.Surface((W, h), pygame.SRCALPHA)
    bar.fill((*FOOTER_BG, 215))
    surf.blit(bar, (0, H - h))
    pygame.draw.line(surf, LINE, (0, H - h), (W, H - h), 1)
    font = UI_FONTS["body"]
    y = H - h + (h - font.get_height()) // 2
    # Measure the hints off-screen first so they can be right-aligned
    scratch = pygame.Surface((W, h), pygame.SRCALPHA)
    hints_w = draw_hints_line(scratch, hints, font, FG, (0, 0), sep_text="     ")
    hints_x = max(S(48), W - S(48) - hints_w)
    if status:
        draw_text(surf, fit_text(status, font, max(0, hints_x - S(96))), font, MUTED, (S(48), y))
    draw_hints_line(surf, hints, font, FG, (hints_x, y), sep_text="     ")
    return h


def grid_move(rects, idx: int, dx: int, dy: int) -> int:
    """Index of the nearest rect in direction (dx, dy) from rects[idx], or idx.
    Left/right stay on the same row; up/down pick the closest tile above/below."""
    if not rects or idx >= len(rects) or rects[idx] is None:
        return idx
    cur = rects[idx]
    best, best_score = idx, None
    for i, r in enumerate(rects):
        if i == idx or r is None:
            continue
        ddx, ddy = r.centerx - cur.centerx, r.centery - cur.centery
        primary = ddx * dx + ddy * dy
        if primary <= 0:
            continue
        if dx and not (r.top < cur.bottom and r.bottom > cur.top):
            continue
        score = primary + 2 * (abs(ddy) if dx else abs(ddx))
        if best_score is None or score < best_score:
            best, best_score = i, score
    return best


def draw_screen_header(title: str, subtitle: str = "") -> int:
    """Title and optional subtitle at the top-left of a screen.
    Returns the y where the screen's content starts."""
    f = UI_FONTS
    margin = S(48)
    y = S(28)
    draw_text(screen, fit_text(title, f["hero"], W - 2 * margin), f["hero"], FG, (margin, y))
    y += f["hero"].get_height() + S(4)
    if subtitle:
        draw_text(screen, fit_text(subtitle, f["body"], W - 2 * margin), f["body"], MUTED, (margin, y))
        y += f["body"].get_height()
    return y + S(24)


def draw_toast(message: str):
    """A short message in an accent pill at the top-right of the screen."""
    f = UI_FONTS
    img = f["body"].render(message, True, ON_ACCENT)
    chip = pygame.Rect(0, 0, img.get_width() + S(28), img.get_height() + S(14))
    chip.topright = (W - S(48), S(34))
    pygame.draw.rect(screen, ACCENT, chip, border_radius=chip.h // 2)
    screen.blit(img, img.get_rect(center=chip.center))


def list_window(count: int, idx: int, top_y: int, pitch: int, bottom_y: int | None = None):
    """Which rows of a list fit between top_y and the button bar, keeping idx
    in view. Returns (first index, number of rows)."""
    bottom_y = (H - S(54) - S(16)) if bottom_y is None else bottom_y
    rows = max(1, min(count, (bottom_y - top_y) // pitch))
    first = 0 if count <= rows else max(0, min(idx - rows // 2, count - rows))
    return first, rows


def draw_list_row(rect, selected: bool, title: str, subtitle: str = "", right_text: str = "", icon: str = "",
                  accent=None, current: bool = False):
    """A rounded row for menus and settings: optional icon, title, subtitle, a
    value on the right, and a tick when it is the current choice."""
    f = UI_FONTS
    accent = accent or ACCENT
    draw_tile(screen, rect, selected, radius=S(12), accent=accent)
    x = rect.x + S(20)
    if icon:
        isz = min(S(30), rect.h - S(20))
        draw_icon(screen, icon, (x + isz // 2, rect.centery), isz, accent if selected else ICON_IDLE)
        x += isz + S(16)
    right_w = 0
    if current:
        badge_r = S(12)
        draw_check_badge(screen, (rect.right - S(20) - badge_r, rect.centery), badge_r, ACCENT)
        right_w = 2 * badge_r + S(16)
    if right_text:
        img = f["body"].render(right_text, True, accent if selected else MUTED)
        screen.blit(img, (rect.right - S(20) - right_w - img.get_width(), rect.centery - img.get_height() // 2))
        right_w += img.get_width() + S(16)
    text_w = rect.right - S(20) - right_w - x
    if subtitle and rect.h >= S(56):
        y = rect.centery - (f["tile"].get_height() + f["small"].get_height() + S(2)) // 2
        draw_text(screen, fit_text(title, f["tile"], text_w), f["tile"], FG, (x, y))
        draw_text(screen, fit_text(subtitle, f["small"], text_w), f["small"], MUTED, (x, y + f["tile"].get_height() + S(2)))
    else:
        draw_text(screen, fit_text(title, f["tile"], text_w), f["tile"], FG, (x, rect.centery - f["tile"].get_height() // 2))


def draw_app_row(rect, key: str, selected: bool, checked: bool = False, installed: bool = False, right_text: str = "",
                 subtitle: str | None = None, subtitle_color=None):
    """An app in a list: monogram, name, description (or subtitle), and
    installed/selected badges."""
    f = UI_FONTS
    draw_tile(screen, rect, selected, radius=S(12))
    mono = rect.h - S(16)
    mono_rect = pygame.Rect(rect.x + S(8), rect.y + S(8), int(mono * 1.6), mono)
    draw_app_icon(screen, mono_rect, key, f["monogram_small"], align_left=True)
    x = mono_rect.right + S(16)
    badge_r = S(11)
    right = rect.right - S(16)
    if checked:
        draw_check_badge(screen, (right - badge_r, rect.centery), badge_r, ACCENT)
        right -= 2 * badge_r + S(10)
    if installed:
        draw_check_badge(screen, (right - badge_r, rect.centery), badge_r, SUCCESS)
        right -= 2 * badge_r + S(10)
    if right_text:
        img = f["body"].render(right_text, True, MUTED)
        screen.blit(img, (right - img.get_width(), rect.centery - img.get_height() // 2))
        right -= img.get_width() + S(12)
    text_w = right - x
    desc = DESCRIPTIONS.get(key, "") if subtitle is None else subtitle
    if desc and rect.h >= S(56):
        y = rect.centery - (f["tile"].get_height() + f["small"].get_height() + S(2)) // 2
        draw_text(screen, fit_text(key, f["tile"], text_w), f["tile"], FG, (x, y))
        draw_text(screen, fit_text(desc, f["small"], text_w), f["small"], subtitle_color or MUTED,
                  (x, y + f["tile"].get_height() + S(2)))
    else:
        draw_text(screen, fit_text(key, f["tile"], text_w), f["tile"], FG, (x, rect.centery - f["tile"].get_height() // 2))


def draw_dialog_backdrop(dialog):
    """Draw the screen a dialog was opened from, dimmed, so the dialog floats over it."""
    under = None
    if dialog in SCREENS:
        i = SCREENS.index(dialog)
        if i > 0:
            under = SCREENS[i - 1]
    if under is None:
        draw_background(screen)
    else:
        try:
            under.draw()
        except Exception:
            draw_background(screen)
    shade = pygame.Surface((W, H), pygame.SRCALPHA)
    shade.fill((0, 0, 0, 165))
    screen.blit(shade, (0, 0))


def draw_dialog_panel(rect, accent=None):
    """The dialog box itself: a raised panel with a thin border."""
    draw_tile(screen, rect, radius=S(20), fill=DIALOG_FILL)
    pygame.draw.rect(screen, accent or DIALOG_BORDER, rect, width=max(1, S(2)), border_radius=S(20))


def draw_app_tile(surf, rect, key: str, selected: bool, checked: bool, installed: bool):
    """One app in a category grid: monogram, name, and installed/selected badges."""
    f = UI_FONTS
    if selected:
        rect = rect.inflate(S(10), S(10))
    draw_tile(surf, rect, selected)
    mono = max(S(32), min(rect.w - S(48), rect.h - f["body"].get_height() - S(48)))
    mono_rect = pygame.Rect(rect.x + S(14), rect.y + S(18), rect.w - S(28), mono)
    draw_app_icon(surf, mono_rect, key, f["monogram"])
    name = f["body"].render(fit_text(key, f["body"], rect.w - S(20)), True, FG)
    surf.blit(name, name.get_rect(midtop=(rect.centerx, mono_rect.bottom + S(12))))
    badge_r = S(12)
    if installed:
        draw_check_badge(surf, (rect.x + S(18), rect.y + S(18)), badge_r, SUCCESS)
    if checked:
        draw_check_badge(surf, (rect.right - S(18), rect.y + S(18)), badge_r, ACCENT)
    elif selected:
        pygame.draw.circle(surf, MUTED, (rect.right - S(18), rect.y + S(18)), badge_r, max(2, S(2)))


def draw_app_details(surf, panel, key: str):
    """Details of the selected app, in the panel beside the grid."""
    f = UI_FONTS
    draw_tile(surf, panel, radius=S(18))
    pad = S(24)
    x = panel.x + pad
    inner_w = panel.w - 2 * pad
    mono = pygame.Rect(x, panel.y + pad, inner_w, S(120))
    draw_app_icon(surf, mono, key, f["monogram_big"], align_left=True)
    y = mono.bottom + S(18)
    for line in wrap(key, inner_w, f["hero"])[:2]:
        draw_text(surf, line, f["hero"], FG, (x, y))
        y += f["hero"].get_height()
    y += S(12)

    # Status chips
    chip_x = x
    if is_installed(key):
        chip = draw_chip(surf, t("installed"), f["small"], (chip_x, y), (196, 245, 218), (24, 82, 54))
        chip_x = chip.right + S(8)
    if any(k == key for k, _cmd in INSTALL_QUEUE):
        chip = draw_chip(surf, t("queued"), f["small"], (chip_x, y), CHIP_FG, CHIP_BG)
        chip_x = chip.right + S(8)
    if SELECTED_APPS.get(key, False):
        badge_r = (f["small"].get_height() + S(8)) // 2
        draw_check_badge(surf, (chip_x + badge_r, y + badge_r), badge_r, ACCENT)
        chip_x += 2 * badge_r + S(8)
    if chip_x != x:
        y += f["small"].get_height() + S(20)

    if is_installed(key):
        draw_text(surf, fit_text(f"{t('last_installed')} {get_last_install_date(key)}", f["small"], inner_w),
                  f["small"], MUTED, (x, y))
        y += f["small"].get_height() + S(6)
    # When the add-on's script last changed, so an older install can be spotted
    updated = script_date(key)
    if updated:
        draw_text(surf, fit_text(f"{t('script_updated')}: {updated}", f["small"], inner_w), f["small"], MUTED, (x, y))
        y += f["small"].get_height() + S(6)
    if is_installed(key) or updated:
        y += S(8)

    # Description, as many lines as fit
    line_h = f["body"].get_height() + S(4)
    max_lines = max(0, (panel.bottom - pad - y) // line_h)
    for line in wrap(DESCRIPTIONS.get(key, ""), inner_w, f["body"])[:max_lines]:
        draw_text(surf, line, f["body"], TEXT_SOFT, (x, y))
        y += line_h

# ------------------------------
# Process runner with live log
# ------------------------------

class Runner:
    def __init__(self):
        self.lines: List[str] = []
        self.proc: subprocess.Popen | None = None
        self.lock = threading.Lock()
        self.done = False
        self.returncode: int | None = None
        self.error_output: str = ""
        self.last_dialog_title: str | None = None
        self.last_dialog_text: str | None = None
        self.last_dialog_type: str | None = None  # Type of dialog (msgbox, yesno, menu)
        self.last_dialog_items: List[str] = []  # Menu items (tag|description pairs)
        self.last_dialog_resp_file: str | None = None  # Response file path
        self.detected_urls: List[str] = []  # URLs found during installation
        self.url_shown = False  # Track if we've already shown the URL dialog
        self.last_line: str = ""  # Track previous line for context
        self.menu_request: dict | None = None  # Menu selection request
        self.menu_response: str | None = None  # User's menu selection response

    def append(self, text: str):
        with self.lock:
            for ln in text.splitlines():
                # Intercept dialog markers emitted by our wrapper
                if ln.startswith("__BUA_DIALOG__"):
                    # Expected formats:
                    # __BUA_DIALOG__ type=<type> title_b64=<...> text_b64=<...> items_b64=<...> resp=<file>
                    # or fallback: __BUA_DIALOG__ type=<type> title=<...> text=<...> items=<...> resp=<file>
                    print(f"[BUA Python] Detected __BUA_DIALOG__ marker: {ln[:100]}")
                    try:
                        parts = ln.split()
                        kv = {}
                        for p in parts[1:]:
                            if "=" in p:
                                k, v = p.split("=", 1)
                                kv[k] = v

                        # Extract dialog type
                        self.last_dialog_type = kv.get("type", "msgbox")
                        print(f"[BUA Python] Parsed dialog type: {self.last_dialog_type}, resp_file: {kv.get('resp')}")

                        # Extract title
                        if "title_b64" in kv:
                            self.last_dialog_title = base64.b64decode(kv["title_b64"]).decode("utf-8", "ignore")
                        elif "title" in kv:
                            self.last_dialog_title = kv["title"]

                        # Extract text
                        if "text_b64" in kv:
                            decoded_text = base64.b64decode(kv["text_b64"]).decode("utf-8", "ignore")
                            self.last_dialog_text = decoded_text.replace("\\n", "\n")
                        elif "text" in kv:
                            self.last_dialog_text = kv["text"].replace("\\n", "\n")

                        # Extract menu items (pipe-separated)
                        if "items_b64" in kv:
                            decoded_items = base64.b64decode(kv["items_b64"]).decode("utf-8", "ignore")
                            self.last_dialog_items = decoded_items.split("|") if decoded_items else []
                        elif "items" in kv:
                            self.last_dialog_items = kv["items"].split("|") if kv["items"] else []

                        # Extract response file path
                        self.last_dialog_resp_file = kv.get("resp")

                    except Exception as e:
                        # If parsing fails, log the error
                        print(f"[BUA Python] Error parsing dialog marker: {e}")
                        import traceback
                        traceback.print_exc()
                    continue

                # Intercept menu selection requests
                if ln.startswith("__BUA_MENU__"):
                    # Format: __BUA_MENU__ title=<...> options=<key1:Label1,key2:Label2,...>
                    try:
                        parts = ln.split(None, 1)[1]  # Get everything after __BUA_MENU__
                        import shlex
                        kv = {}
                        for token in shlex.split(parts):
                            if "=" in token:
                                k, v = token.split("=", 1)
                                kv[k] = v

                        if "title" in kv and "options" in kv:
                            # Parse options: "key1:Label1,key2:Label2"
                            options = []
                            for opt in kv["options"].split(","):
                                if ":" in opt:
                                    key, label = opt.split(":", 1)
                                    options.append((key.strip(), label.strip()))

                            self.menu_request = {
                                "title": kv["title"],
                                "options": options
                            }
                    except Exception as e:
                        print(f"Error parsing menu request: {e}")
                    continue
                self.lines.append(ln)

                # Detect important URLs in output (authentication links, etc.)
                if ("http://" in ln or "https://" in ln) and ln.strip():
                    # Check if this is an important URL (authentication, login, visit, etc.)
                    ln_lower = ln.lower()
                    # Look for auth-related keywords in current or previous line
                    is_important = any(keyword in ln_lower or keyword in self.last_line.lower()
                                     for keyword in ["authenticate", "login", "visit", "authorization", "auth", "setup"])

                    # Exclude warning/config/download URLs and wget/curl output
                    is_excluded = any(keyword in ln_lower for keyword in [
                        "warning", "see http", "config",
                        "download", "downloading", "fetching", "getting",
                        "curl", "wget", "github.com", "raw.githubusercontent",
                        "resolving", "connecting", "saving to", "http request sent",
                        "wohlsoft.ru", "sourceforge.net",
                        ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico"
                    ]) or ln.strip().startswith("--20")  # Exclude wget timestamps like --2025-11-13

                    if is_important and not is_excluded:
                        # Include context if previous line had relevant text
                        if "authenticate" in self.last_line.lower() or "visit" in self.last_line.lower():
                            self.detected_urls.append(self.last_line.strip())
                        self.detected_urls.append(ln.strip())

                self.last_line = ln

                # keep log manageable
                if len(self.lines) > 1000:
                    self.lines = self.lines[-1000:]

    def run(self, cmd: str):
        # Execute the command and wait for completion
        # Add 'wait' to ensure all background processes finish
        # Keep the job's exit code: 'wait' on its own always returns 0
        # The job runs in its own terminal (below), which is closed when the job
        # ends. That sends SIGHUP to anything the job left running, so a service
        # an installer starts in the background (Sunshine's supervisor, for one)
        # stopped as soon as its install finished, until the next reboot. The
        # job ignores SIGHUP, and so does everything it starts.
        full_cmd = f"trap '' HUP; ({cmd}); bua_rc=$?; wait; exit $bua_rc"

        # Create a PTY so the subprocess has a controlling terminal.
        # Scripts that redirect to /dev/tty need a controlling
        # terminal — without one bash errors with
        # "No such device or address".
        master_fd, slave_fd = pty.openpty()

        def set_controlling_tty():
            os.setsid()
            fcntl.ioctl(slave_fd, termios.TIOCSCTTY, 0)

        self.proc = subprocess.Popen(
            ["bash", "-c", full_cmd],
            stdin=slave_fd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            preexec_fn=set_controlling_tty,
            text=True,
            bufsize=1,
        )
        os.close(slave_fd)
        self._pty_master = master_fd  # keep open so slave doesn't get SIGHUP
        output_lines = []
        def reader():
            assert self.proc and self.proc.stdout
            for line in self.proc.stdout:
                if self.done:
                    # Keep draining so a background process never blocks on a full pipe
                    continue
                stripped = line.rstrip("\n")
                self.append(stripped)
                output_lines.append(stripped)
        def waiter():
            assert self.proc
            self.proc.wait()
            # The job is over when its shell exits. Background processes it
            # started (nohup, setsid) inherit the output pipe and keep it open,
            # so don't wait for EOF: give the reader a moment to catch up.
            t.join(timeout=2)
            self.returncode = self.proc.returncode
            # Store last 10 lines for error display
            self.error_output = "\n".join(output_lines[-10:])
            try:
                os.close(self._pty_master)
            except Exception:
                pass
            self.done = True
        t = threading.Thread(target=reader, daemon=True)
        t.start()
        threading.Thread(target=waiter, daemon=True).start()

    def kill(self):
        # Stop the whole job, not just its shell: the job ignores SIGHUP (see
        # run()), so what it started would otherwise keep running after the
        # terminal closes, and a cancelled install would go on in the
        # background. The job has its own process group; BUA's is never hit.
        if self.proc and self.proc.poll() is None:
            try:
                pgid = os.getpgid(self.proc.pid)
                if pgid != os.getpgid(0):
                    os.killpg(pgid, signal.SIGTERM)
                    return
            except Exception:
                pass
            try:
                self.proc.terminate()
            except Exception:
                pass


PERCENT_RE = re.compile(r"(\d{1,3}(?:[.,]\d+)?)\s?%")
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def job_progress(runner: Runner):
    """What the running job is doing: (fraction 0-1 from a percentage in its
    newest line, as curl and wget print them, or None; its newest output line)."""
    with runner.lock:
        lines = [ANSI_RE.sub("", ln).strip() for ln in runner.lines[-20:]]
    lines = [ln for ln in lines if ln and not ln.startswith("[BUA]")]
    last = lines[-1] if lines else ""
    found = PERCENT_RE.findall(last)
    if not found:
        return None, last
    return max(0.0, min(1.0, float(found[-1].replace(",", ".")) / 100)), last


# ------------------------------
# Screens
# ------------------------------

class BaseScreen:
    def handle(self, events):
        pass
    def update(self):
        pass
    def draw(self):
        pass


def search_apps(query: str) -> List[str]:
    """Add-ons whose name or description contains the query, sorted."""
    q = query.lower().strip()
    if not q:
        return []
    return sorted(k for k in APPS if q in k.lower() or q in DESCRIPTIONS.get(k, "").lower())


class MenuScreen(BaseScreen):
    def __init__(self, title: str, items: List[Tuple[str, str]]):
        self.title = title
        # Keep an immutable copy for filtering
        self.all_items = list(items)
        self.items = list(items)
        self.idx = 0
        self.stats = self.calculate_stats() if title == "Batocera Unofficial Add-Ons" else None
        self.search_mode = False
        self.search_query = ""
        self.keyboard = OnScreenKeyboard()
        self.rects = []  # tile positions from the last draw, for grid navigation

    def move(self, dx: int, dy: int):
        if self.rects:
            self.idx = grid_move(self.rects, self.idx, dx, dy)
        elif dx or dy:
            self.idx = (self.idx + (dx or dy)) % len(self.items)

    def calculate_stats(self):
        """Calculate installation statistics"""
        history = load_history()
        total_installed = len([k for k in history if any(e['success'] for e in history[k])])
        
        # Count by category
        category_stats = {}
        for cat_name, app_list in CATEGORIES.items():
            installed = sum(1 for app in app_list if is_installed(app))
            category_stats[cat_name] = (installed, len(app_list))
        
        return {
            'total_installed': total_installed,
            'total_available': len(APPS),
            'category_stats': category_stats
        }

    def handle(self, events):
        # If in search mode, route input to on-screen keyboard
        if self.search_mode:
            key = self.keyboard.handle(events)
            if key:
                if key == "BACKSPACE":
                    self.search_query = self.search_query[:-1]
                elif key == "ENTER":
                    # Submit global search
                    q = self.search_query.lower().strip()
                    self.search_mode = False
                    if q:
                        results = search_apps(q)
                        if results:
                            push_screen(GlobalSearchScreen(query=self.search_query, app_keys=results))
                        else:
                            push_screen(NoResultsScreen(self.search_query))
                    else:
                        # Empty query: just close keyboard
                        pass
                elif key == "EXIT":
                    # Cancel search entirely
                    self.search_mode = False
                    self.search_query = ""
                else:
                    self.search_query += key
            # While typing, ignore other inputs
            return

        # Process analog stick for navigation (arcade cabinet support)
        analog_v, analog_h = process_analog_navigation(events)
        if analog_v or analog_h:
            self.move(analog_h, analog_v)

        for e in events:
            if e.type == pygame.QUIT:
                clean_exit(0)
            if e.type == pygame.KEYDOWN:
                # Toggle search on the main menu with X
                if e.key == pygame.K_x:
                    self.search_mode = True
                    self.search_query = ""
                    return
                if e.key == pygame.K_DOWN:
                    self.move(0, 1)
                if e.key == pygame.K_UP:
                    self.move(0, -1)
                if e.key == pygame.K_LEFT:
                    self.move(-1, 0)
                if e.key == pygame.K_RIGHT:
                    self.move(1, 0)
                # Keyboard A -> Enter (activate per hints)
                if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.activate()
                if e.key == pygame.K_ESCAPE:
                    if self.title != "Batocera Unofficial Add-Ons":
                        pop_screen()
                    else:
                        clean_exit(0)
            if e.type == pygame.JOYHATMOTION:
                # D-Pad (hat y is +1 for up, the screen's y runs down)
                x, y = e.value
                if x or y:
                    self.move(x, -y)
            if e.type == pygame.JOYBUTTONDOWN:
                # Normalize to logical buttons via BTN_*
                if e.button in (BTN_A,):
                    self.activate()
                if e.button in (BTN_B, BTN_BACK):
                    if self.title != "Batocera Unofficial Add-Ons":
                        pop_screen()
                if e.button in (BTN_START,):
                    self.activate()
                # X button enters search
                if e.button == BTN_X:
                    self.search_mode = True
                    self.search_query = ""
                    return

    def filter_items(self):
        """(Unused during global search) Retained for potential future filtering."""
        self.items = list(self.all_items)
        self.idx = 0

    def activate(self):
        name, _desc = self.items[self.idx]
        # Map translated names back to English category keys
        category_map = {
            t("games"): "Games",
            t("windows_freeware"): "Windows Freeware",
            t("game_utilities"): "Game Utilities",
            t("system_utilities"): "System Utilities",
            t("developer_tools"): "Developer Tools",
            t("docker_menu"): "Docker Menu",
        }

        if name == t("exit"):
            clean_exit(0)
        if name in SPECIAL_TOPLEVEL_RUN:
            cmd = SPECIAL_TOPLEVEL_RUN[name]
            push_screen(RunListScreen([(name, cmd)], title=name))
            return
        if name == t("custom_wine"):
            push_screen(WineTypeMenu())
            return
        if name == t("settings"):
            push_screen(SettingsScreen())
            return
        if name == t("updater"):
            # The Updater runs from main. If it couldn't be downloaded when
            # BUA started, try again now, and say so if it still can't.
            if UPDATER_LOAD_ERROR and not load_updater_package():
                push_screen(InfoDialog(t("updater"), [
                    t("updater_cannot_check").replace("{error}", UPDATER_LOAD_ERROR[:160])]))
                return
            push_screen(UpdaterScreen())
            return
        if name == t("doctor"):
            push_screen(RunListScreen([(name, DOCTOR_CMD)], title=name))
            return
        # category -> check list screen
        english_name = category_map.get(name, name)
        if english_name in CATEGORIES:
            apps = sorted(CATEGORIES[english_name])
            push_screen(ChecklistScreen(category=name, app_keys=apps))

    def draw(self):
        draw_background(screen)
        f = UI_FONTS
        margin = S(48)
        top_y = S(28)
        header_h = S(56)

        # Header: logo on the left, overall progress on the right
        drew_logo = False
        if WHEEL_SURF is not None:
            try:
                trimmed = WHEEL_SURF.subsurface(WHEEL_SURF.get_bounding_rect()).copy()
                scale = header_h / trimmed.get_height()
                logo = pygame.transform.smoothscale(trimmed, (int(trimmed.get_width() * scale), header_h))
                screen.blit(logo, (margin, top_y))
                drew_logo = True
            except Exception:
                pass
        if not drew_logo:
            draw_text(screen, self.title, f["hero"], FG, (margin, top_y + (header_h - f["hero"].get_height()) // 2))
        if self.stats:
            inst, total = self.stats['total_installed'], self.stats['total_available']
            label = f"{t('installed')}: {inst} {t('of')} {total} {t('addons')}"
            img = f["body"].render(label, True, FG)
            bar = pygame.Rect(0, 0, max(img.get_width(), S(240)), S(6))
            bar.topright = (W - margin, top_y + header_h // 2 + S(6))
            screen.blit(img, (bar.right - img.get_width(), bar.top - img.get_height() - S(6)))
            pygame.draw.rect(screen, CARD_HI, bar, border_radius=bar.h // 2)
            if total and inst:
                done = bar.copy()
                done.w = max(bar.h, int(bar.w * inst / total))
                pygame.draw.rect(screen, SUCCESS, done, border_radius=bar.h // 2)

        # Create reverse mapping from translated to English category names
        category_map = {
            t("games"): "Games",
            t("windows_freeware"): "Windows Freeware",
            t("game_utilities"): "Game Utilities",
            t("system_utilities"): "System Utilities",
            t("developer_tools"): "Developer Tools",
            t("docker_menu"): "Docker Menu",
        }

        # Categories get big tiles; Custom Wine, Updater, Settings and Exit a row of small ones
        big = [i for i, (name, _d) in enumerate(self.items) if category_map.get(name, name) in CATEGORIES]
        small = [i for i in range(len(self.items)) if i not in big]
        footer_h = S(54)
        desc_h = S(44)
        gap = S(18)
        small_h = S(76) if small else 0
        grid_top = top_y + header_h + S(30)
        grid_bottom = H - footer_h - desc_h - (small_h + gap if small else 0)
        cols = 3 if len(big) > 4 else max(1, len(big))
        rows = math.ceil(len(big) / cols) if big else 0
        tile_w = (W - 2 * margin - (cols - 1) * gap) // cols
        tile_h = max(S(110), min(S(200), (grid_bottom - grid_top - (rows - 1) * gap) // max(1, rows)))

        rects = [None] * len(self.items)
        for n, i in enumerate(big):
            r, c = divmod(n, cols)
            rects[i] = pygame.Rect(margin + c * (tile_w + gap), grid_top + r * (tile_h + gap), tile_w, tile_h)
        if small:
            small_y = grid_top + rows * (tile_h + gap) if rows else grid_top
            small_w = (W - 2 * margin - (len(small) - 1) * gap) // len(small)
            for n, i in enumerate(small):
                rects[i] = pygame.Rect(margin + n * (small_w + gap), small_y, small_w, small_h)
        self.rects = rects

        icons = dict(HOME_ICONS)
        icons.update({"Custom Wine": "wine", "Updater": "update", "Doctor": "doctor", "Settings": "gear", "Exit": "power"})
        special = {t("custom_wine"): "Custom Wine", t("updater"): "Updater", t("doctor"): "Doctor",
                   t("settings"): "Settings", t("exit"): "Exit"}

        # Selected tile last, so its enlarged outline sits on top of its neighbours
        for i in [i for i in range(len(self.items)) if i != self.idx] + [self.idx]:
            name, _desc = self.items[i]
            selected = i == self.idx
            rect = rects[i].inflate(S(10), S(10)) if selected else rects[i]
            draw_tile(screen, rect, selected)
            english = category_map.get(name, special.get(name, name))
            kind = icons.get(english, "")
            icon_color = ACCENT if selected else ICON_IDLE
            if english == "Exit" and selected:
                icon_color = (240, 96, 96)
            if i in big:
                isz = S(52)
                pad = S(24)
                draw_icon(screen, kind, (rect.x + pad + isz // 2, rect.y + pad + isz // 2), isz, icon_color)
                draw_text(screen, fit_text(name, f["tile"], rect.w - 2 * pad), f["tile"], FG,
                          (rect.x + pad, rect.bottom - S(64)))
                if self.stats and english in self.stats['category_stats']:
                    inst, total = self.stats['category_stats'][english]
                    count = f["small"].render(f"{inst} / {total}", True, SUCCESS if inst else MUTED)
                    bar = pygame.Rect(rect.x + pad, rect.bottom - S(28), rect.w - 2 * pad - count.get_width() - S(12), S(5))
                    pygame.draw.rect(screen, TRACK, bar, border_radius=bar.h // 2)
                    if total and inst:
                        done = bar.copy()
                        done.w = max(bar.h, int(bar.w * inst / total))
                        pygame.draw.rect(screen, SUCCESS, done, border_radius=bar.h // 2)
                    screen.blit(count, (bar.right + S(12), bar.centery - count.get_height() // 2))
            else:
                isz = S(36)
                pad = S(20)
                draw_icon(screen, kind, (rect.x + pad + isz // 2, rect.centery), isz, icon_color)
                label_x = rect.x + pad + isz + S(16)
                draw_text(screen, fit_text(name, f["tile"], rect.right - pad - label_x), f["tile"], FG,
                          (label_x, rect.centery - f["tile"].get_height() // 2))

        # Description of the selected tile, above the button bar
        desc = self.items[self.idx][1]
        desc_y = H - footer_h - desc_h + (desc_h - f["body"].get_height()) // 2
        draw_text(screen, fit_text(desc, f["body"], W - 2 * margin), f["body"], MUTED, (margin, desc_y))

        draw_footer(screen, f"A={t('hint_open')} | X={t('hint_search')} | Back={t('hint_back_settings')}",
                    f"{t('input')}: {input_style_label()}")

        # Search keyboard over the dimmed home screen
        if self.search_mode:
            self.keyboard.draw(screen, self.search_query)


class ConfirmDialog(BaseScreen):
    def __init__(self, title: str, message: List[str], on_confirm, on_cancel):
        self.title = title
        self.message = message  # List of lines
        self.on_confirm = on_confirm
        self.on_cancel = on_cancel
        self.selected = 0  # 0 = Yes, 1 = No

    def handle(self, events):
        # Process analog stick for navigation (arcade cabinet support)
        _analog_v, analog_h = process_analog_navigation(events)
        if analog_h != 0:  # Left or Right
            self.selected = 1 - self.selected

        for e in events:
            if e.type == pygame.QUIT:
                clean_exit(0)
            if e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_LEFT, pygame.K_RIGHT):
                    self.selected = 1 - self.selected
                if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):  # Confirm (Enter)
                    self.activate()
                if e.key == pygame.K_ESCAPE:  # Cancel (Esc)
                    self.on_cancel()
                    pop_screen()
            if e.type == pygame.JOYHATMOTION:
                x, _y = e.value
                if x != 0:
                    self.selected = 1 - self.selected
            if e.type == pygame.JOYBUTTONDOWN:
                if e.button in (BTN_A, BTN_START):  # A or Start
                    self.activate()
                if e.button in (BTN_B, BTN_BACK):  # B or Back
                    self.on_cancel()
                    pop_screen()

    def activate(self):
        if self.selected == 0:
            self.on_confirm()
        else:
            self.on_cancel()
        pop_screen()

    def draw(self):
        draw_dialog_backdrop(self)
        f = UI_FONTS
        dialog_w = min(W - S(80), S(760))
        line_h = f["body"].get_height() + S(6)
        button_h = S(50)
        # Wrap the message rather than cut it off; empty lines stay as gaps
        lines = []
        for line in self.message:
            lines.extend(wrap(line, dialog_w - S(60), f["body"]) or [""])
        dialog_h = min(H - S(80), S(28) + f["hero"].get_height() + S(18) + line_h * len(lines)
                       + S(24) + button_h + S(28))
        dialog_x = (W - dialog_w) // 2
        dialog_y = (H - dialog_h) // 2
        draw_dialog_panel(pygame.Rect(dialog_x, dialog_y, dialog_w, dialog_h))
        draw_text(screen, fit_text(self.title, f["hero"], dialog_w - S(60)), f["hero"], FG, (dialog_x + S(30), dialog_y + S(28)))

        # Yes and No buttons
        button_w = S(170)
        button_y = dialog_y + dialog_h - button_h - S(28)

        msg_y = dialog_y + S(28) + f["hero"].get_height() + S(18)
        for line in lines:
            if msg_y + line_h > button_y - S(12):
                break  # only on a screen too small for the whole message
            draw_text(screen, line, f["body"], TEXT_SOFT, (dialog_x + S(30), msg_y))
            msg_y += line_h

        for n, (label, color) in enumerate(((t("yes"), ACCENT), (t("no"), (220, 90, 90)))):
            rect = pygame.Rect(0, button_y, button_w, button_h)
            rect.centerx = dialog_x + dialog_w // 2 + (2 * n - 1) * (button_w // 2 + S(12))
            pygame.draw.rect(screen, color if self.selected == n else CARD_HI, rect, border_radius=button_h // 2)
            img = f["tile"].render(label, True, ON_ACCENT if n == 0 and self.selected == n else FG)
            screen.blit(img, img.get_rect(center=rect.center))


class InfoDialog(BaseScreen):
    border_color = None  # the dialog's border and OK button; None: the theme's accent

    def __init__(self, title: str, message: List[str], on_close=None):
        self.title = title
        self.message = message
        self.on_close = on_close

    def handle(self, events):
        for e in events:
            if e.type == pygame.QUIT:
                clean_exit(0)
            if e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_KP_ENTER):
                    if self.on_close:
                        try:
                            self.on_close()
                        except Exception:
                            pass
                    pop_screen()
            if e.type == pygame.JOYBUTTONDOWN:
                if e.button in (BTN_A, BTN_B, BTN_BACK, BTN_START):  # A/B/Back/Start
                    if self.on_close:
                        try:
                            self.on_close()
                        except Exception:
                            pass
                    pop_screen()

    def draw(self):
        draw_dialog_backdrop(self)

        dialog_w = min(W - S(120), S(900))
        dialog_h = min(H - S(120), S(600))
        dialog_x = (W - dialog_w) // 2
        dialog_y = (H - dialog_h) // 2
        dialog_rect = pygame.Rect(dialog_x, dialog_y, dialog_w, dialog_h)
        draw_dialog_panel(dialog_rect, self.border_color or ACCENT)

        draw_text(screen, fit_text(self.title, UI_FONTS["hero"], dialog_w - S(60)), UI_FONTS["hero"], FG,
                  (dialog_x + S(30), dialog_y + S(28)))

        # Message box area
        msg_rect = pygame.Rect(dialog_x + S(30), dialog_y + S(90), dialog_w - S(60), dialog_h - S(160))
        pygame.draw.rect(screen, PANEL_DARK, msg_rect, border_radius=10)

        # Render multi-line text with wrapping
        y = msg_rect.y + S(10)
        for raw_line in self.message:
            if not raw_line:
                y += S(8)
                continue
            for ln in wrap(raw_line, msg_rect.w - S(20), FONT):
                if y > msg_rect.bottom - S(20):
                    break
                draw_text(screen, ln, FONT, TEXT_MSG, (msg_rect.x + S(10), y))
                y += S(22)

        # OK button
        btn_w, btn_h = S(120), S(45)
        btn_rect = pygame.Rect(dialog_x + (dialog_w - btn_w)//2, dialog_y + dialog_h - S(60), btn_w, btn_h)
        pygame.draw.rect(screen, self.border_color or ACCENT, btn_rect, border_radius=btn_h // 2)
        ok_img = UI_FONTS["tile"].render(t("ok"), True, FG if self.border_color else ON_ACCENT)
        screen.blit(ok_img, ok_img.get_rect(center=btn_rect.center))


class ChangelogDialog(BaseScreen):
    """Display changelog on first run when content exists"""
    def __init__(self):
        pass

    def handle(self, events):
        for e in events:
            if e.type == pygame.QUIT:
                clean_exit(0)
            if e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_KP_ENTER):
                    mark_changelog_shown()
                    pop_screen()
            if e.type == pygame.JOYBUTTONDOWN:
                if e.button in (BTN_A, BTN_B, BTN_BACK, BTN_START):
                    mark_changelog_shown()
                    pop_screen()

    def draw(self):
        draw_dialog_backdrop(self)

        dialog_w = min(W - S(120), S(900))
        dialog_h = min(H - S(120), S(700))
        dialog_x = (W - dialog_w) // 2
        dialog_y = (H - dialog_h) // 2
        dialog_rect = pygame.Rect(dialog_x, dialog_y, dialog_w, dialog_h)
        draw_dialog_panel(dialog_rect)

        # Title
        title_text = "What's New"
        draw_text(screen, title_text, UI_FONTS["hero"], FG, (dialog_x + S(30), dialog_y + S(28)))

        # Changelog content area
        msg_rect = pygame.Rect(dialog_x + S(30), dialog_y + S(90), dialog_w - S(60), dialog_h - S(160))
        pygame.draw.rect(screen, PANEL_DARK, msg_rect, border_radius=10)

        # Render changelog text with wrapping
        y = msg_rect.y + S(15)
        for raw_line in CHANGELOG.split('\n'):
            if not raw_line:
                y += S(8)
                continue
            for ln in wrap(raw_line, msg_rect.w - S(20), FONT):
                if y > msg_rect.bottom - S(20):
                    break
                draw_text(screen, ln, FONT, TEXT_MSG, (msg_rect.x + S(10), y))
                y += S(22)

        # Close button
        btn_w, btn_h = S(120), S(45)
        btn_rect = pygame.Rect(dialog_x + (dialog_w - btn_w)//2, dialog_y + dialog_h - S(60), btn_w, btn_h)
        pygame.draw.rect(screen, ACCENT, btn_rect, border_radius=btn_h // 2)
        ok_img = UI_FONTS["tile"].render(t("ok"), True, ON_ACCENT)
        screen.blit(ok_img, ok_img.get_rect(center=btn_rect.center))


class InteractiveDialog(BaseScreen):
    """Dialog for yes/no questions, menu selections, and checklists from bash scripts"""
    def __init__(self, dialog_type: str, title: str, message: str, items: List[str], resp_file: str):
        """
        dialog_type: 'yesno', 'menu', or 'checklist'
        title: Dialog title
        message: Dialog message/question
        items: For menu/checklist: list of alternating tags, descriptions, and status (on/off). For yesno: empty list.
        resp_file: Path to file where response should be written
        """
        self.dialog_type = dialog_type
        self.title = title
        self.message = message.split("\n")  # Split into lines for rendering
        self.resp_file = resp_file
        self.idx = 0
        self.scroll_offset = 0

        if dialog_type == "menu":
            # Parse items as alternating tag/description pairs
            self.options = []
            for i in range(0, len(items), 2):
                if i + 1 < len(items):
                    tag = items[i]
                    desc = items[i + 1]
                    self.options.append((tag, desc))
            self.checked = []  # Not used for menu
        elif dialog_type == "checklist":
            # Parse items as alternating tag/description/status triples
            self.options = []
            self.checked = []
            for i in range(0, len(items), 3):
                if i + 2 < len(items):
                    tag = items[i]
                    desc = items[i + 1]
                    status = items[i + 2]
                    self.options.append((tag, desc))
                    # Status is "on" or "off"
                    self.checked.append(status.lower() == "on")
        else:  # yesno
            self.options = [("0", "Yes"), ("1", "No")]
            self.checked = []

    def handle(self, events):
        for e in events:
            if e.type == pygame.QUIT:
                clean_exit(0)
            if e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_DOWN,):
                    self.idx = (self.idx + 1) % len(self.options)
                if e.key in (pygame.K_UP,):
                    self.idx = (self.idx - 1) % len(self.options)
                if e.key == pygame.K_SPACE:
                    # Toggle checkbox for checklist mode
                    if self.dialog_type == "checklist" and 0 <= self.idx < len(self.checked):
                        self.checked[self.idx] = not self.checked[self.idx]
                if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.select()
                if e.key == pygame.K_ESCAPE:
                    self.cancel()
            if e.type == pygame.JOYHATMOTION:
                _x, y = e.value
                if y == -1:
                    self.idx = (self.idx + 1) % len(self.options)
                elif y == 1:
                    self.idx = (self.idx - 1) % len(self.options)
            if e.type == pygame.JOYBUTTONDOWN:
                if e.button == BTN_X:
                    # Toggle checkbox with X button
                    if self.dialog_type == "checklist" and 0 <= self.idx < len(self.checked):
                        self.checked[self.idx] = not self.checked[self.idx]
                if e.button in (BTN_A, BTN_START):
                    self.select()
                if e.button in (BTN_B, BTN_BACK):
                    self.cancel()

    def select(self):
        """User confirmed selection"""
        if self.dialog_type == "checklist":
            # For checklist, return quoted list of selected tags
            selected = [self.options[i][0] for i in range(len(self.options)) if self.checked[i]]
            response = " ".join(f'"{tag}"' for tag in selected)
            self.write_response(response)
        else:
            # For menu/yesno, return single tag
            tag, _label = self.options[self.idx]
            self.write_response(tag)
        pop_screen()

    def cancel(self):
        """User cancelled - write cancel response"""
        if self.dialog_type == "yesno":
            self.write_response("1")  # No/cancel
        else:  # menu/checklist
            self.write_response("")  # Empty string for cancel
        pop_screen()

    def write_response(self, response: str):
        """Write response to file so bash script can continue"""
        try:
            with open(self.resp_file, "w") as f:
                f.write(response)
        except Exception as e:
            print(f"Error writing response to {self.resp_file}: {e}")

    def draw(self):
        draw_dialog_backdrop(self)

        # Dialog box
        dialog_w = min(W - S(80), S(900))
        dialog_h = min(H - S(100), S(700))
        dialog_x = (W - dialog_w) // 2
        dialog_y = (H - dialog_h) // 2
        dialog_rect = pygame.Rect(dialog_x, dialog_y, dialog_w, dialog_h)
        draw_dialog_panel(dialog_rect)

        # Title
        draw_text(screen, fit_text(self.title, UI_FONTS["hero"], dialog_w - S(60)), UI_FONTS["hero"], FG,
                  (dialog_x + S(30), dialog_y + S(28)))

        # Message box area: grows with the message (e.g. a warning that lists
        # apps), leaving room for up to 3 options below it
        msg_y = dialog_y + S(80)
        text_w = dialog_w - S(80)
        needed_h = S(20)
        for raw_line in self.message:
            needed_h += S(8) if not raw_line else S(22) * len(wrap(raw_line, text_w, FONT))
        max_msg_h = dialog_h - S(80) - S(50) - S(30) - min(len(self.options), 3) * S(50)
        msg_h = max(S(120), min(needed_h, max_msg_h))
        msg_rect = pygame.Rect(dialog_x + S(30), msg_y, dialog_w - S(60), msg_h)
        pygame.draw.rect(screen, PANEL_DARK, msg_rect, border_radius=10)

        # Render message text
        y = msg_rect.y + S(10)
        for raw_line in self.message:
            if not raw_line:
                y += S(8)
                continue
            for ln in wrap(raw_line, msg_rect.w - S(20), FONT):
                if y > msg_rect.bottom - S(20):
                    break
                draw_text(screen, ln, FONT, TEXT_MSG, (msg_rect.x + S(10), y))
                y += S(22)

        # Hints
        if self.dialog_type == "checklist":
            hint = f"X={t('hint_toggle') or 'Toggle'} | A={t('hint_confirm') or 'Confirm'} | B={t('hint_cancel') or 'Cancel'}"
        else:
            hint = f"A={t('hint_select') or 'Select'} | B={t('hint_cancel') or 'Cancel'}"
        draw_hints_line(screen, hint, FONT_SMALL, ACCENT, (dialog_x + S(30), msg_rect.bottom + S(15)))

        # Options list area
        list_y = msg_rect.bottom + S(50)
        list_h = dialog_h - (list_y - dialog_y) - S(30)
        item_h = S(50)

        # Calculate scrolling
        visible_items = get_visible_items(list_h, item_h)

        if self.idx < self.scroll_offset:
            self.scroll_offset = self.idx
        elif self.idx >= self.scroll_offset + visible_items:
            self.scroll_offset = self.idx - visible_items + 1

        max_scroll = max(0, len(self.options) - visible_items)
        self.scroll_offset = max(0, min(self.scroll_offset, max_scroll))

        # Draw options (only visible ones)
        for i in range(self.scroll_offset, min(len(self.options), self.scroll_offset + visible_items)):
            tag, label = self.options[i]
            display_index = i - self.scroll_offset
            opt_y = list_y + display_index * item_h

            opt_rect = pygame.Rect(dialog_x + S(30), opt_y, dialog_w - S(60), item_h - S(5))

            if i == self.idx:
                pygame.draw.rect(screen, SELECT, opt_rect, border_radius=8)
                pygame.draw.rect(screen, ACCENT, opt_rect, width=3, border_radius=8)
            else:
                pygame.draw.rect(screen, PANEL_DARK, opt_rect, border_radius=8)

            # Draw checkbox for checklist mode
            text_x = opt_rect.x + S(15)
            if self.dialog_type == "checklist":
                # Draw checkbox
                checkbox_size = S(20)
                checkbox_x = opt_rect.x + S(15)
                checkbox_y = opt_rect.y + (opt_rect.h - checkbox_size) // 2
                checkbox_rect = pygame.Rect(checkbox_x, checkbox_y, checkbox_size, checkbox_size)

                # Box outline
                pygame.draw.rect(screen, FG, checkbox_rect, width=2, border_radius=3)

                # Checkmark if checked
                if self.checked[i]:
                    # Draw X mark
                    pygame.draw.line(screen, ACCENT,
                                   (checkbox_x + S(4), checkbox_y + S(4)),
                                   (checkbox_x + checkbox_size - S(4), checkbox_y + checkbox_size - S(4)), 3)
                    pygame.draw.line(screen, ACCENT,
                                   (checkbox_x + checkbox_size - S(4), checkbox_y + S(4)),
                                   (checkbox_x + S(4), checkbox_y + checkbox_size - S(4)), 3)

                text_x = checkbox_x + checkbox_size + S(15)

            draw_text(screen, label, FONT, FG, (text_x, opt_rect.y + S(12)))

        # Draw scroll indicators if needed
        if len(self.options) > visible_items:
            # Show up arrow if not at top
            if self.scroll_offset > 0:
                arrow_up_y = list_y - S(15)
                pygame.draw.polygon(screen, ACCENT, [
                    (dialog_x + dialog_w // 2, arrow_up_y - S(10)),
                    (dialog_x + dialog_w // 2 - S(10), arrow_up_y),
                    (dialog_x + dialog_w // 2 + S(10), arrow_up_y)
                ])

            # Show down arrow if not at bottom
            if self.scroll_offset + visible_items < len(self.options):
                arrow_down_y = list_y + list_h + S(5)
                pygame.draw.polygon(screen, ACCENT, [
                    (dialog_x + dialog_w // 2, arrow_down_y + S(10)),
                    (dialog_x + dialog_w // 2 - S(10), arrow_down_y),
                    (dialog_x + dialog_w // 2 + S(10), arrow_down_y)
                ])


class MenuSelectionDialog(BaseScreen):
    def __init__(self, title: str, options: List[Tuple[str, str]], callback):
        """
        options: List of (key, label) tuples
        callback: Function to call with selected key
        """
        self.title = title
        self.options = options
        self.callback = callback
        self.idx = 0
        self.scroll_offset = 0

    def handle(self, events):
        # Process analog stick for navigation (arcade cabinet support)
        analog_v, _analog_h = process_analog_navigation(events)
        if analog_v == 1:  # Down
            self.idx = (self.idx + 1) % len(self.options)
        elif analog_v == -1:  # Up
            self.idx = (self.idx - 1) % len(self.options)

        for e in events:
            if e.type == pygame.QUIT:
                clean_exit(0)
            if e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_DOWN,):
                    self.idx = (self.idx + 1) % len(self.options)
                if e.key in (pygame.K_UP,):
                    self.idx = (self.idx - 1) % len(self.options)
                if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.select()
                if e.key == pygame.K_ESCAPE:
                    pop_screen()
            if e.type == pygame.JOYHATMOTION:
                _x, y = e.value
                if y == -1:
                    self.idx = (self.idx + 1) % len(self.options)
                elif y == 1:
                    self.idx = (self.idx - 1) % len(self.options)
            if e.type == pygame.JOYBUTTONDOWN:
                if e.button in (BTN_A, BTN_START):
                    self.select()
                if e.button in (BTN_B, BTN_BACK):
                    pop_screen()

    def select(self):
        key, _label = self.options[self.idx]
        self.callback(key)
        pop_screen()

    def draw(self):
        draw_dialog_backdrop(self)

        # Dialog box
        dialog_w = min(W - S(80), S(800))
        dialog_h = min(H - S(100), S(600))
        dialog_x = (W - dialog_w) // 2
        dialog_y = (H - dialog_h) // 2
        dialog_rect = pygame.Rect(dialog_x, dialog_y, dialog_w, dialog_h)
        draw_dialog_panel(dialog_rect)

        # Title
        draw_text(screen, fit_text(self.title, UI_FONTS["hero"], dialog_w - S(60)), UI_FONTS["hero"], FG,
                  (dialog_x + S(30), dialog_y + S(28)))

        # Hints
        hint = f"A={t('hint_select')} | B={t('hint_return')}"
        draw_hints_line(screen, hint, FONT_SMALL, ACCENT, (dialog_x + S(30), dialog_y + S(70)))

        # Options list area
        list_y = dialog_y + S(110)
        list_h = dialog_h - S(150)

        # Calculate scrolling
        item_h = S(50)
        visible_items = get_visible_items(list_h, item_h)

        if self.idx < self.scroll_offset:
            self.scroll_offset = self.idx
        elif self.idx >= self.scroll_offset + visible_items:
            self.scroll_offset = self.idx - visible_items + 1

        max_scroll = max(0, len(self.options) - visible_items)
        self.scroll_offset = max(0, min(self.scroll_offset, max_scroll))

        # Draw options
        for i in range(self.scroll_offset, min(len(self.options), self.scroll_offset + visible_items)):
            _key, label = self.options[i]
            display_index = i - self.scroll_offset
            opt_y = list_y + display_index * item_h

            opt_rect = pygame.Rect(dialog_x + S(30), opt_y, dialog_w - S(60), item_h - S(5))

            if i == self.idx:
                pygame.draw.rect(screen, SELECT, opt_rect, border_radius=8)
                pygame.draw.rect(screen, ACCENT, opt_rect, width=3, border_radius=8)
            else:
                pygame.draw.rect(screen, PANEL_DARK, opt_rect, border_radius=8)

            draw_text(screen, label, FONT, FG, (opt_rect.x + S(15), opt_rect.y + S(12)))


class WineTypeMenu(BaseScreen):
    """Menu for selecting Wine/Proton variant type"""
    def __init__(self):
        self.options = [
            ('vanilla', 'Wine & Proton (Vanilla)'),
            ('tkg', 'Wine-TKG-Staging'),
            ('wine-ge', 'Wine-GE Custom'),
            ('ge-proton', 'Proton-GE Custom'),
        ]
        self.idx = 0
        self.scroll_offset = 0
    
    def handle(self, events):
        for e in events:
            if e.type == pygame.QUIT:
                clean_exit(0)
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    pop_screen(); return
                if e.key in (pygame.K_DOWN,):
                    self.idx = (self.idx + 1) % len(self.options)
                if e.key in (pygame.K_UP,):
                    self.idx = (self.idx - 1) % len(self.options)
                if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.select()
            if e.type == pygame.JOYHATMOTION:
                _x, y = e.value
                if y == -1:
                    self.idx = (self.idx + 1) % len(self.options)
                elif y == 1:
                    self.idx = (self.idx - 1) % len(self.options)
            if e.type == pygame.JOYBUTTONDOWN:
                if e.button in (BTN_A, BTN_START):
                    self.select()
                if e.button in (BTN_B, BTN_BACK):
                    pop_screen(); return
    
    def select(self):
        wine_type, _label = self.options[self.idx]
        push_screen(WineSelectionScreen(wine_type))
    
    def draw(self):
        draw_background(screen)
        top = draw_screen_header("Select Wine/Proton Version")
        draw_footer(screen, f"A={t('hint_select')} | B={t('hint_return')}")
        pitch, row_h = S(76), S(66)
        first, rows = list_window(len(self.options), self.idx, top, pitch)
        self.scroll_offset = first
        for i in range(first, min(len(self.options), first + rows)):
            _wine_type, label = self.options[i]
            rect = pygame.Rect(S(48), top + (i - first) * pitch, W - 2 * S(48), row_h)
            draw_list_row(rect, i == self.idx, label, icon="wine")


class WineSelectionScreen(BaseScreen):
    """Screen for selecting Wine/Proton versions from GitHub releases"""
    def __init__(self, wine_type: str):
        """
        wine_type: 'vanilla', 'tkg', 'wine-ge', or 'ge-proton'
        """
        self.wine_type = wine_type
        self.title = {
            'vanilla': 'Wine & Proton (Vanilla)',
            'tkg': 'Wine-TKG-Staging',
            'wine-ge': 'Wine-GE Custom',
            'ge-proton': 'Proton-GE Custom'
        }.get(wine_type, wine_type)
        
        self.versions = []
        self.idx = 0
        self.scroll_offset = 0
        self.loading = True
        self.error = None
        self.selected_version = None
        
        # Start background fetch
        threading.Thread(target=self._fetch_versions, daemon=True).start()
    
    def _fetch_versions(self):
        """Fetch available wine versions from GitHub API"""
        try:
            import json
            
            repos = {
                'vanilla': ('Kron4ek/Wine-Builds', None),
                'tkg': ('Kron4ek/Wine-Builds', 'staging-tkg'),
                'wine-ge': ('GloriousEggroll/wine-ge-custom', None),
                'ge-proton': ('GloriousEggroll/proton-ge-custom', None)
            }
            
            owner_repo, filter_str = repos.get(self.wine_type, ('Kron4ek/Wine-Builds', None))
            
            api_url = f"https://api.github.com/repos/{owner_repo}/releases?per_page=100"
            req = urllib.request.Request(api_url, headers={"User-Agent": "BUA"})
            
            with urllib.request.urlopen(req, timeout=10) as response:
                releases = json.loads(response.read().decode('utf-8'))
            
            # Filter and sort versions
            for release in releases:
                tag = release.get('tag_name', '')
                name = release.get('name', tag)
                
                # Apply filter if needed
                if filter_str and not any(filter_str in asset.get('name', '') for asset in release.get('assets', [])):
                    continue
                
                # Check for valid assets
                if any(asset.get('name', '').endswith(('.tar.xz', '.tar.gz')) for asset in release.get('assets', [])):
                    self.versions.append({'tag': tag, 'name': name})
            
            if not self.versions:
                self.error = "No versions found"
            
        except Exception as e:
            self.error = f"Error fetching versions: {str(e)[:100]}"
        finally:
            self.loading = False
    
    def handle(self, events):
        if self.loading or not self.versions:
            for e in events:
                if e.type == pygame.QUIT:
                    pygame.quit(); sys.exit(0)
                if e.type == pygame.KEYDOWN:
                    if e.key == pygame.K_ESCAPE:
                        pop_screen(); return
                if e.type == pygame.JOYBUTTONDOWN:
                    if e.button in (BTN_B, BTN_BACK):
                        pop_screen(); return
            return
        
        for e in events:
            if e.type == pygame.QUIT:
                clean_exit(0)
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    pop_screen(); return
                if e.key in (pygame.K_DOWN,):
                    self.idx = (self.idx + 1) % len(self.versions)
                if e.key in (pygame.K_UP,):
                    self.idx = (self.idx - 1) % len(self.versions)
                if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.select_version()
            if e.type == pygame.JOYHATMOTION:
                _x, y = e.value
                if y == -1:
                    self.idx = (self.idx + 1) % len(self.versions)
                elif y == 1:
                    self.idx = (self.idx - 1) % len(self.versions)
            if e.type == pygame.JOYBUTTONDOWN:
                if e.button in (BTN_A, BTN_START):
                    self.select_version()
                if e.button in (BTN_B, BTN_BACK):
                    pop_screen(); return
    
    def select_version(self):
        """Install selected wine version"""
        version = self.versions[self.idx]
        tag = version['tag']

        # Build inline installation script based on wine type
        repos = {
            'vanilla': ('Kron4ek/Wine-Builds', 'amd64.tar.xz', None),
            'tkg': ('Kron4ek/Wine-Builds', 'amd64.tar.xz', 'staging-tkg'),
            'wine-ge': ('GloriousEggroll/wine-ge-custom', 'x86_64.tar.xz', None),
            'ge-proton': ('GloriousEggroll/proton-ge-custom', 'tar.gz', None)
        }

        repo, file_ext, filter_str = repos.get(self.wine_type, ('Kron4ek/Wine-Builds', 'amd64.tar.xz', None))

        # Build filter clause for asset selection
        if filter_str:
            filter_clause = f'| select(.name | contains("{filter_str}"))'
        else:
            filter_clause = ''
        # GE-Proton 11+ ships an x86_64 and an aarch64 tarball (older releases
        # one, without an architecture in its name): never the ARM one here.
        # contains, not test: Batocera's jq has no regex support.
        filter_clause += ' | select((.name | contains("aarch64") or contains("arm64")) | not)'

        # Create inline installation script
        # Build the jq filter with proper escaping
        jq_filter = f'.[] | select(.tag_name == "{tag}") | .assets[] {filter_clause} | select(.name | endswith("{file_ext}")) | .browser_download_url'

        install_script = f'''set -e
INSTALL_DIR="/userdata/system/wine/custom/"
VERSION="{tag}"
REPO="{repo}"
FILE_EXT="{file_ext}"

echo "Fetching release information for $VERSION..."
release_data=$(curl -s "https://api.github.com/repos/$REPO/releases?per_page=100")

echo "Finding download URL..."
url=$(echo "$release_data" | jq -r '{jq_filter}' | head -n1)

if [[ -z "$url" ]]; then
    echo "No compatible download found for $VERSION"
    exit 1
fi

echo "Creating directory..."
mkdir -p "$INSTALL_DIR/wine-$VERSION"
cd "$INSTALL_DIR/wine-$VERSION"

echo "Downloading $VERSION from $url..."
wget -q --tries=10 --no-check-certificate --no-cache --no-cookies --show-progress -O "wine-$VERSION.$FILE_EXT" "$url"

if [ -f "wine-$VERSION.$FILE_EXT" ]; then
    echo "Unpacking Wine $VERSION..."
    tar --strip-components=1 -xf "wine-$VERSION.$FILE_EXT"
    rm "wine-$VERSION.$FILE_EXT"
    echo "Installation of Wine $VERSION complete!"
else
    echo "Failed to download Wine $VERSION"
    exit 1
fi'''

        push_screen(RunListScreen([(f"{self.title} - {tag}", install_script)], title=self.title))
    
    def draw(self):
        draw_background(screen)
        f = UI_FONTS
        if self.loading:
            top = draw_screen_header(self.title)
            draw_spinner(screen, (S(48) + S(14), top + S(14)), S(14), ACCENT)
            draw_text(screen, "Fetching available versions from GitHub...", f["body"], MUTED,
                      (S(48) + S(40), top + S(14) - f["body"].get_height() // 2))
            draw_footer(screen, f"B={t('hint_return')}")
            return
        if self.error:
            top = draw_screen_header(f"{self.title} - Error")
            draw_text(screen, self.error, f["body"], (232, 92, 92), (S(48), top))
            draw_footer(screen, f"B={t('hint_return')}")
            return

        top = draw_screen_header(self.title, f"{len(self.versions)} versions")
        draw_footer(screen, f"A={t('hint_select')} | B={t('hint_return')}")
        pitch, row_h = S(76), S(66)
        first, rows = list_window(len(self.versions), self.idx, top, pitch)
        self.scroll_offset = first
        for i in range(first, min(len(self.versions), first + rows)):
            version = self.versions[i]
            rect = pygame.Rect(S(48), top + (i - first) * pitch, W - 2 * S(48), row_h)
            draw_list_row(rect, i == self.idx, version["name"], f"Tag: {version['tag']}", icon="wine")


class ChecklistScreen(BaseScreen):
    def __init__(self, category: str, app_keys: List[str]):
        global SELECTED_APPS
        self.category = category
        self.all_items = app_keys
        self.items = app_keys  # Filtered list
        self.idx = 0
        # Use global SELECTED_APPS, initialize new keys if needed
        for k in self.all_items:
            if k not in SELECTED_APPS:
                SELECTED_APPS[k] = False
        self.queue_message = ""
        self.queue_message_time = 0
        self.search_mode = False
        self.search_query = ""
        self.last_action_time = 0
        self.action_cooldown = 0.2  # 200ms cooldown to prevent double inputs
        self.keyboard = OnScreenKeyboard()
        self.cols = 1        # grid columns from the last draw, for navigation
        self.scroll_row = 0  # first grid row on screen

    def move(self, dx: int, dy: int):
        """Move the selection around the grid; left/right stay on the row."""
        if not self.items:
            return
        n, cols = len(self.items), max(1, self.cols)
        if dx:
            new = self.idx + dx
            if 0 <= new < n and new // cols == self.idx // cols:
                self.idx = new
        if dy:
            new = self.idx + dy * cols
            # Down from a row above a shorter last row lands on its last tile
            if dy > 0 and new >= n and (n - 1) // cols > self.idx // cols:
                new = n - 1
            if 0 <= new < n:
                self.idx = new

    def handle(self, events):
        current_time = pygame.time.get_ticks() / 1000.0
        # Category screens do not support on-screen keyboard search

        # Process analog stick for navigation (arcade cabinet support)
        analog_v, analog_h = process_analog_navigation(events)
        if analog_v or analog_h:
            self.move(analog_h, analog_v)

        for e in events:
            if e.type == pygame.QUIT:
                clean_exit(0)
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    pop_screen()
                    return
                if e.key == pygame.K_DOWN:
                    self.move(0, 1)
                if e.key == pygame.K_UP:
                    self.move(0, -1)
                if e.key == pygame.K_LEFT:
                    self.move(-1, 0)
                if e.key == pygame.K_RIGHT:
                    self.move(1, 0)
                # Match hints: Enter toggles selection (A)
                if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    if current_time - self.last_action_time > self.action_cooldown:
                        key = self.items[self.idx]
                        # Special handling for Custom Wine - show wine type menu instead
                        if key == "Custom Wine":
                            push_screen(WineTypeMenu())
                        else:
                            SELECTED_APPS[key] = not SELECTED_APPS[key]
                        self.last_action_time = current_time
                # A to select all / deselect all (keyboard)
                if e.key == pygame.K_a:
                    if all(SELECTED_APPS.get(k, False) for k in self.items):
                        for key in self.items:
                            SELECTED_APPS[key] = False
                    else:
                        for key in self.items:
                            SELECTED_APPS[key] = True
                # Space opens the queue/add action (Start)
                if e.key == pygame.K_SPACE:
                    if current_time - self.last_action_time > self.action_cooldown:
                        self.install_selected()
                        self.last_action_time = current_time
                # (Removed keyboard Y shortcut; A handles select all per hints)
            if e.type == pygame.JOYHATMOTION:
                # hat y is +1 for up, the screen's y runs down
                x, y = e.value
                if x or y:
                    self.move(x, -y)
            if e.type == pygame.JOYBUTTONDOWN:
                if e.button in (BTN_A,):  # A
                    if current_time - self.last_action_time > self.action_cooldown:
                        key = self.items[self.idx]
                        # Special handling for Custom Wine - show wine type menu instead
                        if key == "Custom Wine":
                            push_screen(WineTypeMenu())
                        else:
                            SELECTED_APPS[key] = not SELECTED_APPS[key]
                        self.last_action_time = current_time
                if e.button in (BTN_START,):  # Start
                    if current_time - self.last_action_time > self.action_cooldown:
                        self.install_selected()
                        self.last_action_time = current_time
                if e.button in (BTN_B, BTN_BACK):  # B/Back
                    pop_screen(); return
                if e.button == BTN_Y:  # Y button -> toggle select all
                    if all(SELECTED_APPS.get(k, False) for k in self.items):
                        for key in self.items:
                            SELECTED_APPS[key] = False
                    else:
                        for key in self.items:
                            SELECTED_APPS[key] = True

    def filter_items(self):
        """
        Filter the visible app list (by key or description) within this category.
        Previously this mistakenly filtered TOP_LEVEL tuples, breaking search.
        """
        q = self.search_query.lower().strip()
        if not q:
            self.items = list(self.all_items)
        else:
            def matches(k: str) -> bool:
                if q in k.lower():
                    return True
                return q in DESCRIPTIONS.get(k, "").lower()
            self.items = [k for k in self.all_items if matches(k)]
        self.idx = 0

    def install_selected(self):
        selected_items = [(k, APPS[k]) for k, v in SELECTED_APPS.items() if v]

        if selected_items:
            # Check if any are already installed
            already_installed = [(k, cmd) for k, cmd in selected_items if is_installed(k)]
            not_installed = [(k, cmd) for k, cmd in selected_items if not is_installed(k)]
            
            if already_installed and not not_installed:
                # All selected are already installed - show confirmation
                names = [k for k, _ in already_installed]
                last_date = get_last_install_date(names[0])
                
                if len(already_installed) == 1:
                    msg = [
                        f"{names[0]} {t('previously_installed')}",
                        f"{t('last_installed')} {last_date}",
                        "",
                        t("install_again")
                    ]
                else:
                    msg = [
                        f"{len(already_installed)} {t('selected_installed')}",
                        f"{t('last_prefix')} {last_date})",
                        "",
                        t("install_them_again")
                    ]
                
                def on_confirm():
                    for item in already_installed:
                        if item not in INSTALL_QUEUE:
                            INSTALL_QUEUE.append(item)
                    for k in SELECTED_APPS:
                        SELECTED_APPS[k] = False
                    self.queue_message = f"{t('added')} {len(already_installed)} {t('to_queue')}"
                    self.queue_message_time = pygame.time.get_ticks() / 1000.0
                
                def on_cancel():
                    pass

                push_screen(ConfirmDialog(t("reinstall_confirmation"), msg, on_confirm, on_cancel))
                
            else:
                # Add all to queue (with confirmation if some are installed)
                if already_installed:
                    names = ", ".join([k for k, _ in already_installed[:3]])
                    if len(already_installed) > 3:
                        names += f" {t('and')} {len(already_installed) - 3} {t('more')}"

                    msg = [
                        f"{t('some_installed')} {names}",
                        "",
                        f"{t('items_to_queue')}"
                    ]
                    
                    def on_confirm():
                        for item in selected_items:
                            if item not in INSTALL_QUEUE:
                                INSTALL_QUEUE.append(item)
                        for k in SELECTED_APPS:
                            SELECTED_APPS[k] = False
                        self.queue_message = f"{t('added')} {len(selected_items)} {t('to_queue')}"
                        self.queue_message_time = pygame.time.get_ticks() / 1000.0

                    def on_cancel():
                        pass

                    push_screen(ConfirmDialog(t("add_to_queue"), msg, on_confirm, on_cancel))
                else:
                    # None installed, add directly
                    for item in selected_items:
                        if item not in INSTALL_QUEUE:
                            INSTALL_QUEUE.append(item)
                    for k in SELECTED_APPS:
                        SELECTED_APPS[k] = False
                    self.queue_message = f"{t('added')} {len(selected_items)} {t('to_queue')}"
                    self.queue_message_time = pygame.time.get_ticks() / 1000.0
        else:
            # No items selected - show queue
            push_screen(QueueScreen())

    def draw(self):
        draw_background(screen)
        f = UI_FONTS
        margin = S(48)
        top_y = S(28)
        installed_count = sum(1 for k in self.all_items if is_installed(k))

        # Header: category name, counts, and the "added to queue" message
        draw_text(screen, self.category, f["hero"], FG, (margin, top_y))
        sub_y = top_y + f["hero"].get_height() + S(4)
        draw_text(screen, f"{t('installed')}: {installed_count}/{len(self.all_items)}     {t('queue')}: {len(INSTALL_QUEUE)}",
                  f["body"], MUTED, (margin, sub_y))
        current_time = pygame.time.get_ticks() / 1000.0
        if self.queue_message and (current_time - self.queue_message_time) < 2.0:
            img = f["body"].render(self.queue_message, True, ON_ACCENT)
            chip = pygame.Rect(0, 0, img.get_width() + S(28), img.get_height() + S(14))
            chip.topright = (W - margin, top_y + S(6))
            pygame.draw.rect(screen, ACCENT, chip, border_radius=chip.h // 2)
            screen.blit(img, img.get_rect(center=chip.center))

        any_selected = any(SELECTED_APPS.get(k, False) for k in self.items) if self.items else False
        all_selected = all(SELECTED_APPS.get(k, False) for k in self.items) if self.items else False
        y_label = t("hint_remove_all") if all_selected else t("hint_add_all")
        start_label = t("hint_start") if any_selected else t("queue")
        footer_h = draw_footer(
            screen,
            f"A={t('hint_toggle')} | Y={y_label} | Start={start_label} | B={t('hint_return')}",
            f"{t('input')}: {input_style_label()}",
        )

        grid_top = sub_y + f["body"].get_height() + S(26)
        grid_bottom = H - footer_h - S(20)
        if not self.items:
            draw_text(screen, t("no_addons_category"), f["body"], MUTED, (margin, grid_top))
            return

        # Grid of app tiles on the left, details of the selected app on the right
        panel_w = max(S(300), int(W * 0.3))
        panel = pygame.Rect(W - margin - panel_w, grid_top, panel_w, grid_bottom - grid_top)
        grid_w = panel.x - S(32) - margin
        gap = S(16)
        cols = max(1, (grid_w + gap) // (S(150) + gap))
        tile_w = (grid_w - (cols - 1) * gap) // cols
        grid_h = grid_bottom - grid_top
        rows_visible = max(1, (grid_h + gap) // (int(tile_w * 0.8) + gap))
        tile_h = min(int(tile_w * 1.05), (grid_h - (rows_visible - 1) * gap) // rows_visible)
        self.cols = cols
        total_rows = math.ceil(len(self.items) / cols)
        sel_row = self.idx // cols
        if sel_row < self.scroll_row:
            self.scroll_row = sel_row
        if sel_row >= self.scroll_row + rows_visible:
            self.scroll_row = sel_row - rows_visible + 1
        self.scroll_row = max(0, min(self.scroll_row, total_rows - rows_visible))

        first = self.scroll_row * cols
        shown = range(first, min(len(self.items), first + rows_visible * cols))
        for i in [i for i in shown if i != self.idx] + ([self.idx] if self.idx in shown else []):
            r, c = divmod(i - first, cols)
            rect = pygame.Rect(margin + c * (tile_w + gap), grid_top + r * (tile_h + gap), tile_w, tile_h)
            key = self.items[i]
            draw_app_tile(screen, rect, key, i == self.idx, SELECTED_APPS.get(key, False), is_installed(key))

        # Scroll bar when not every row fits
        if total_rows > rows_visible:
            track = pygame.Rect(panel.x - S(18), grid_top, S(4), grid_bottom - grid_top)
            pygame.draw.rect(screen, CARD, track, border_radius=track.w // 2)
            thumb = track.copy()
            thumb.h = max(S(24), track.h * rows_visible // total_rows)
            thumb.y = track.y + (track.h - thumb.h) * self.scroll_row // max(1, total_rows - rows_visible)
            pygame.draw.rect(screen, MUTED, thumb, border_radius=track.w // 2)

        draw_app_details(screen, panel, self.items[self.idx])


class GlobalSearchScreen(BaseScreen):
    def __init__(self, query: str, app_keys: List[str]):
        global SELECTED_APPS
        self.query = query
        self.all_items = app_keys  # flat list of matching keys
        self.items = app_keys
        self.idx = 0
        # Use global SELECTED_APPS, initialize new keys if needed
        for k in self.all_items:
            if k not in SELECTED_APPS:
                SELECTED_APPS[k] = False
        self.queue_message = ""
        self.queue_message_time = 0
        self.last_action_time = 0
        self.action_cooldown = 0.2
        # Build grouped flat list with non-selectable headers
        self.key_to_cat = {}
        for cat, keys in CATEGORIES.items():
            for k in keys:
                if k in self.all_items and k not in self.key_to_cat:
                    self.key_to_cat[k] = cat
        # Any keys not in CATEGORIES fall into 'Other'
        for k in self.all_items:
            if k not in self.key_to_cat:
                self.key_to_cat[k] = 'Other'
        self.collapsed = set()  # categories currently collapsed
        self.flat = self._build_flat_grouped(self.all_items)

    def _build_flat_grouped(self, app_keys: List[str]):
        grouped: Dict[str, List[str]] = {}
        for k in app_keys:
            grouped.setdefault(self.key_to_cat.get(k, 'Other'), []).append(k)
        # Sort categories by name and items alphabetically
        flat = []
        for cat in sorted(grouped.keys()):
            keys = sorted(grouped[cat])
            flat.append(("header", cat, len(keys)))
            if cat not in self.collapsed:
                for k in keys:
                    flat.append(("app", k))
        return flat

    def handle(self, events):
        current_time = pygame.time.get_ticks() / 1000.0

        # Process analog stick for navigation (arcade cabinet support)
        analog_v, _analog_h = process_analog_navigation(events)
        if analog_v == 1:  # Down
            self.idx = (self.idx + 1) % len(self.flat)
        elif analog_v == -1:  # Up
            self.idx = (self.idx - 1) % len(self.flat)

        for e in events:
            if e.type == pygame.QUIT:
                clean_exit(0)
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    pop_screen(); return
                if e.key in (pygame.K_DOWN,):
                    self.idx = (self.idx + 1) % len(self.flat)
                if e.key in (pygame.K_UP,):
                    self.idx = (self.idx - 1) % len(self.flat)
                if e.key == pygame.K_x:
                    self.toggle_header()
                if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    if current_time - self.last_action_time > self.action_cooldown and self.flat:
                        item = self.flat[self.idx]
                        if item[0] == "app":
                            key = item[1]
                            SELECTED_APPS[key] = not SELECTED_APPS[key]
                            self.last_action_time = current_time
                # A toggles select all in current view (keyboard)
                if e.key == pygame.K_a:
                    # Build list of visible app keys
                    visible_apps = [it[1] for it in self.flat if it[0] == "app"]
                    if all(SELECTED_APPS.get(k, False) for k in visible_apps):
                        for k in visible_apps:
                            SELECTED_APPS[k] = False
                    else:
                        for k in visible_apps:
                            SELECTED_APPS[k] = True
                if e.key == pygame.K_SPACE:
                    if current_time - self.last_action_time > self.action_cooldown:
                        self.install_selected()
                        self.last_action_time = current_time
                # No 'select all' via keyboard; Y is reserved on gamepad only
            if e.type == pygame.JOYHATMOTION:
                _x, y = e.value
                if y == -1:
                    self.idx = (self.idx + 1) % len(self.flat)
                elif y == 1:
                    self.idx = (self.idx - 1) % len(self.flat)
            if e.type == pygame.JOYBUTTONDOWN:
                if e.button in (BTN_A,):  # A
                    if current_time - self.last_action_time > self.action_cooldown and self.flat:
                        item = self.flat[self.idx]
                        if item[0] == "app":
                            key = item[1]
                            SELECTED_APPS[key] = not SELECTED_APPS[key]
                            self.last_action_time = current_time
                if e.button == BTN_X:  # X -> collapse/expand category
                    self.toggle_header()
                if e.button in (BTN_START,):  # Start -> install
                    if current_time - self.last_action_time > self.action_cooldown:
                        self.install_selected()
                        self.last_action_time = current_time
                if e.button in (BTN_B, BTN_BACK):  # B/Back
                    pop_screen(); return

    def toggle_header(self):
        if not self.flat:
            return
        item = self.flat[self.idx]
        if item[0] == "header":
            cat = item[1]
            if cat in self.collapsed:
                self.collapsed.remove(cat)
            else:
                self.collapsed.add(cat)
            self.flat = self._build_flat_grouped(self.all_items)
            # Keep selection on the same header if possible
            for i, it in enumerate(self.flat):
                if it[0] == "header" and it[1] == cat:
                    self.idx = i
                    break

    def install_selected(self):
        selected_items = [(k, APPS[k]) for k, v in SELECTED_APPS.items() if v]
        if not selected_items:
            push_screen(QueueScreen()); return
        for item in selected_items:
            if item not in INSTALL_QUEUE:
                INSTALL_QUEUE.append(item)
        for k in SELECTED_APPS:
            SELECTED_APPS[k] = False
        self.queue_message = f"Added {len(selected_items)} item(s) to queue"
        self.queue_message_time = pygame.time.get_ticks() / 1000.0

    def draw(self):
        draw_background(screen)
        f = UI_FONTS
        margin = S(48)
        top = draw_screen_header(f"{t('search_results')}: '{self.query}'",
                                 f"{t('found')} {len(self.all_items)} add-ons     {t('queue')}: {len(INSTALL_QUEUE)}")
        current_time = pygame.time.get_ticks() / 1000.0
        if self.queue_message and (current_time - self.queue_message_time) < 2.0:
            draw_toast(self.queue_message)

        if not self.all_items:
            draw_text(screen, t("no_search_match"), f["body"], MUTED, (margin, top))
            draw_footer(screen, f"B={t('hint_return')}")
            return

        any_selected = any(SELECTED_APPS.values())
        start_label = t("hint_start") if any_selected else t("queue")
        draw_footer(screen, f"A={t('hint_toggle')} | Start={start_label} | X={t('hint_collapse_expand')} | B={t('hint_return')}")

        # Category headings and the apps under them
        pitch, row_h = S(70), S(60)
        first, rows = list_window(len(self.flat), self.idx, top, pitch)
        for i in range(first, min(len(self.flat), first + rows)):
            item = self.flat[i]
            y = top + (i - first) * pitch
            selected = i == self.idx
            if item[0] == "header":
                cat, count = item[1], item[2]
                rect = pygame.Rect(margin, y + S(8), W - 2 * margin, row_h - S(8))
                if selected:
                    draw_tile(screen, rect, True, radius=S(12))
                # Chevron: right when collapsed, down when expanded
                cx, cy, a = rect.x + S(24), rect.centery, S(7)
                pts = [(cx - a // 2, cy - a), (cx + a // 2, cy), (cx - a // 2, cy + a)] if cat in self.collapsed \
                    else [(cx - a, cy - a // 2), (cx, cy + a // 2), (cx + a, cy - a // 2)]
                pygame.draw.lines(screen, ACCENT, False, pts, max(2, S(3)))
                label = f["tile"].render(cat, True, FG if selected else MUTED)
                lx = rect.x + S(48)
                screen.blit(label, (lx, rect.centery - label.get_height() // 2))
                # Count badge, then a line to the right edge
                img = f["small"].render(str(count), True, ON_ACCENT if selected else FG)
                chip = pygame.Rect(0, 0, max(img.get_width() + S(16), img.get_height() + S(8)), img.get_height() + S(8))
                chip.midleft = (lx + label.get_width() + S(12), rect.centery)
                pygame.draw.rect(screen, ACCENT if selected else CARD_HI, chip, border_radius=chip.h // 2)
                screen.blit(img, img.get_rect(center=chip.center))
                if chip.right + S(16) < rect.right - S(20):
                    pygame.draw.line(screen, TRACK, (chip.right + S(16), rect.centery),
                                     (rect.right - S(20), rect.centery), max(1, S(1)))
                continue
            key = item[1]
            rect = pygame.Rect(margin, y, W - 2 * margin, row_h)
            draw_app_row(rect, key, selected, SELECTED_APPS.get(key, False), is_installed(key))


class NoResultsScreen(BaseScreen):
    def __init__(self, query: str):
        self.query = query

    def handle(self, events):
        for e in events:
            if e.type == pygame.QUIT:
                clean_exit(0)
            if e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.search_again(); return
                if e.key == pygame.K_ESCAPE:
                    pop_screen(); return
            if e.type == pygame.JOYBUTTONDOWN:
                if e.button in (BTN_A, BTN_START):
                    self.search_again(); return
                if e.button in (BTN_B, BTN_BACK):
                    pop_screen(); return

    def search_again(self):
        """Back to the screen the search came from, with the keyboard open on the same text."""
        pop_screen()
        if SCREENS and isinstance(SCREENS[-1], MenuScreen):
            SCREENS[-1].search_mode = True
            SCREENS[-1].search_query = self.query

    def draw(self):
        draw_background(screen)
        f = UI_FONTS
        draw_screen_header(t("search_results"))
        footer_h = S(54)
        mid = (H - footer_h) // 2
        draw_icon(screen, "search", (W // 2, mid - S(70)), S(84), TEXT_FAINT)
        title = fit_text(f"{t('no_addons_found')} '{self.query}'", f["hero"], W - S(96))
        img = f["hero"].render(title, True, FG)
        screen.blit(img, img.get_rect(midtop=(W // 2, mid)))
        tip = f["body"].render(t("search_try_again"), True, MUTED)
        screen.blit(tip, tip.get_rect(midtop=(W // 2, mid + img.get_height() + S(12))))
        draw_footer(screen, f"A={t('hint_search_again')} | B={t('hint_return')}")

class QueueScreen(BaseScreen):
    def __init__(self):
        self.idx = 0

    def handle(self, events):
        # Process analog stick for navigation (arcade cabinet support)
        analog_v, _analog_h = process_analog_navigation(events)
        if analog_v == 1 and INSTALL_QUEUE:  # Down
            self.idx = (self.idx + 1) % (len(INSTALL_QUEUE) + 1)
        elif analog_v == -1 and INSTALL_QUEUE:  # Up
            self.idx = (self.idx - 1) % (len(INSTALL_QUEUE) + 1)

        for e in events:
            if e.type == pygame.QUIT:
                clean_exit(0)
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    pop_screen(); return
                if e.key in (pygame.K_DOWN,):
                    if INSTALL_QUEUE:
                        self.idx = (self.idx + 1) % (len(INSTALL_QUEUE) + 1)
                if e.key in (pygame.K_UP,):
                    if INSTALL_QUEUE:
                        self.idx = (self.idx - 1) % (len(INSTALL_QUEUE) + 1)
                # Reorder with PageUp/PageDown (keyboard)
                if e.key == pygame.K_PAGEUP:
                    self.move_item(-1)
                if e.key == pygame.K_PAGEDOWN:
                    self.move_item(1)
                # Clear via Y key
                if e.key == pygame.K_y:
                    # Clear entire queue
                    INSTALL_QUEUE.clear()
                    self.idx = 0
                # Enter key behavior: if on START row, start install; otherwise remove item
                if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    if self.idx == len(INSTALL_QUEUE) and INSTALL_QUEUE:
                        # On START row - begin install
                        self.start_install()
                    elif 0 <= self.idx < len(INSTALL_QUEUE):
                        # On queue item - remove it
                        INSTALL_QUEUE.pop(self.idx)
                        if self.idx >= len(INSTALL_QUEUE) and self.idx > 0:
                            self.idx -= 1
                # Space key always starts install if queue has items
                if e.key == pygame.K_SPACE:
                    if INSTALL_QUEUE:
                        self.start_install()
            if e.type == pygame.JOYHATMOTION:
                _x, y = e.value
                if y == -1 and INSTALL_QUEUE:
                    self.idx = (self.idx + 1) % (len(INSTALL_QUEUE) + 1)
                elif y == 1 and INSTALL_QUEUE:
                    self.idx = (self.idx - 1) % (len(INSTALL_QUEUE) + 1)
            if e.type == pygame.JOYBUTTONDOWN:
                if e.button in (BTN_A,):  # A - remove item or start install
                    if self.idx == len(INSTALL_QUEUE) and INSTALL_QUEUE:
                        self.start_install()
                    elif 0 <= self.idx < len(INSTALL_QUEUE):
                        INSTALL_QUEUE.pop(self.idx)
                        if self.idx >= len(INSTALL_QUEUE) and self.idx > 0:
                            self.idx -= 1
                # LB/RB for moving items within the queue
                if e.button == BTN_LB:  # LB
                    self.move_item(-1)
                if e.button == BTN_RB:  # RB
                    self.move_item(1)
                if e.button == BTN_Y:  # Y -> clear entire queue
                    INSTALL_QUEUE.clear()
                    self.idx = 0
                if e.button in (BTN_START,):  # Start - begin install
                    if INSTALL_QUEUE:
                        self.start_install()
                if e.button in (BTN_B, BTN_BACK):  # B/Back
                    pop_screen(); return

    def start_install(self):
        if INSTALL_QUEUE:
            jobs = list(INSTALL_QUEUE)
            INSTALL_QUEUE.clear()
            push_screen(RunListScreen(jobs, title=t("installing_from_queue")))

    def draw(self):
        draw_background(screen)
        f = UI_FONTS
        margin = S(48)
        top = draw_screen_header(t("installation_queue"), f"{len(INSTALL_QUEUE)} {t('queue_items')}")

        if not INSTALL_QUEUE:
            draw_text(screen, t("queue_empty"), f["hero"], FG, (margin, top + S(40)))
            draw_text(screen, t("queue_add_items"), f["body"], MUTED, (margin, top + S(40) + f["hero"].get_height() + S(8)))
            draw_footer(screen, f"B={t('hint_return')} | Back={t('hint_back_settings')}")
            return

        on_start_row = self.idx == len(INSTALL_QUEUE)
        a_label = t("hint_start") if on_start_row else t("hint_remove")
        draw_footer(screen, f"A={a_label} | LB={t('hint_move_up')} | RB={t('hint_move_down')} | "
                            f"Y={t('hint_clear')} | Start={t('hint_begin')} | B={t('hint_return')}")

        # Queue items, then the start row as the last item
        pitch, row_h = S(70), S(60)
        total_rows = len(INSTALL_QUEUE) + 1
        first, rows = list_window(total_rows, self.idx, top, pitch)
        for i in range(first, min(total_rows, first + rows)):
            rect = pygame.Rect(margin, top + (i - first) * pitch, W - 2 * margin, row_h)
            if i < len(INSTALL_QUEUE):
                name, _cmd = INSTALL_QUEUE[i]
                draw_app_row(rect, name, i == self.idx, installed=is_installed(name), right_text=f"#{i + 1}")
            else:
                selected = i == self.idx
                if selected:
                    rect = rect.inflate(S(8), S(8))
                draw_tile(screen, rect, selected, radius=S(12), fill=ACCENT if selected else QUEUE_IDLE)
                label = f"{t('start_install')} ({len(INSTALL_QUEUE)} {t('items_lowercase')})"
                img = f["tile"].render(label, True, ON_ACCENT if selected else FG)
                tri = S(14)
                cx = rect.centerx - (img.get_width() + tri + S(14)) // 2
                pygame.draw.polygon(screen, ON_ACCENT if selected else FG,
                                    [(cx, rect.centery - tri // 2 - S(2)), (cx, rect.centery + tri // 2 + S(2)), (cx + tri, rect.centery)])
                screen.blit(img, (cx + tri + S(14), rect.centery - img.get_height() // 2))

    def move_item(self, delta: int):
        # Move the currently selected queue item up/down
        if 0 <= self.idx < len(INSTALL_QUEUE):
            new_idx = max(0, min(self.idx + delta, len(INSTALL_QUEUE) - 1))
            if new_idx != self.idx:
                item = INSTALL_QUEUE.pop(self.idx)
                INSTALL_QUEUE.insert(new_idx, item)
                self.idx = new_idx


UNINSTALL_SUFFIX = " (Uninstall)"  # the Updater's uninstall jobs are named "<App> (Uninstall)"


def job_label(name: str) -> str:
    """A job's app name, without the suffix of an uninstall job."""
    return name[:-len(UNINSTALL_SUFFIX)] if name.endswith(UNINSTALL_SUFFIX) else name


def job_verb(name: str) -> str:
    """'Uninstalling' for an uninstall job, 'Installing' for the rest."""
    return t("uninstalling") if name.endswith(UNINSTALL_SUFFIX) else t("installing")


def download_with_retries(download: str) -> str:
    """Shell that runs a "curl ... <script>" into $TMPSCRIPT, trying up to 3
    times. On some home networks GitHub drops many IPv6 connections, so the
    last try uses IPv4. $TMPSCRIPT is empty when every try failed."""
    if re.match(r"curl\s", download):
        download = "curl $net " + download[len("curl"):].strip()
    return (f"for net in '' '' -4; do {download} > \"$TMPSCRIPT\" && [ -s \"$TMPSCRIPT\" ] && break; "
            f": > \"$TMPSCRIPT\"; sleep 2; done; ")


class RunListScreen(BaseScreen):
    def __init__(self, jobs: List[Tuple[str, str]], title: str = None):
        self.jobs = jobs
        self.title = title if title is not None else t("running_installers")
        self.runner = Runner()
        self.current = 0
        self.started = False
        self.all_finished = False
        self.spinner_frame = 0
        self.spinner_chars = ["|", "/", "-", "\\"]
        self.job_results = []  # Track success/failure of each job
        self.show_log = False  # Toggle to show error log
        self.pulse_offset = 0  # For animated progress bar pulse
        self.job_best = {}  # job index -> highest percentage it printed (0-1)
        self.bar_shown = 0.0  # overall bar as drawn; glides towards its target

    def start_next(self):
        if self.current >= len(self.jobs):
            self.all_finished = True
            return
        name, cmd = self.jobs[self.current]
        # Create a fresh runner for each job
        self.runner = Runner()

        # Wrap all 'dialog' calls globally to capture end-of-install messages
        dialog_wrap = ""
        if not os.environ.get("BUA_DISABLE_DIALOG_WRAP"):
            dialog_wrap = (
                # Save original stderr to fd9 before any script redirections can change fd2.
                # This ensures __BUA_DIALOG__ markers always reach BUA's pipe even when
                # scripts use fd-swapping patterns like '3>&1 1>&2 2>&3' or '2>&1 >/dev/tty'
                "exec 9>&2; "
                "function dialog(){ "
                "echo '[BUA] Dialog called with:' \"$@\" >&9; "
                "local dtype=\"\" title=\"\" text=\"\" menu_items=\"\"; "
                "local next_title=0 next_text=0 skip_count=0 skip_backtitle=0; "
                "for arg in \"$@\"; do "
                "  case \"$arg\" in "
                "    --title) next_title=1 ;; "
                "    --backtitle|--timeout|--default-button|--yes-label|--no-label|--ok-label|--cancel-label|--extra-label) skip_backtitle=1 ;; "
                "    --msgbox) dtype=\"msgbox\"; next_text=1 ;; "
                "    --infobox) dtype=\"infobox\"; next_text=1 ;; "
                "    --yesno) dtype=\"yesno\"; next_text=1 ;; "
                "    --menu) dtype=\"menu\"; next_text=1 ;; "
                "    --checklist) dtype=\"checklist\"; next_text=1 ;; "
                "    --stdout|--clear|--defaultno|--extra-button) ;; "
                "    *) "
                "      if [ $skip_backtitle -eq 1 ]; then skip_backtitle=0; "
                "      elif [ $next_title -eq 1 ]; then title=\"$arg\"; next_title=0; "
                "      elif [ $next_text -eq 1 ]; then text=\"$arg\"; next_text=0; skip_count=3; "
                "      elif [ $skip_count -gt 0 ]; then skip_count=$((skip_count - 1)); "
                "      elif [ \"$dtype\" = \"menu\" ] || [ \"$dtype\" = \"checklist\" ]; then "
                "        if [ -z \"$menu_items\" ]; then menu_items=\"$arg\"; else menu_items=\"$menu_items|$arg\"; fi; "
                "      fi ;; "
                "  esac; "
                "done; "
                "if [ -n \"$dtype\" ]; then "
                "  echo '[BUA] Detected dtype:' \"$dtype\" 'title:' \"$title\" >&9; "
                "  echo '[BUA] Menu items:' \"$menu_items\" >&9; "
                "  local resp_file=\"/tmp/bua_dialog_$$_$RANDOM$RANDOM.resp\"; rm -f \"$resp_file\"; "
                "  if command -v base64 >/dev/null 2>&1; then "
                "    t_b64=$(printf %s \"$title\" | base64 -w0 2>/dev/null || printf %s \"$title\" | base64); "
                "    m_b64=$(printf %s \"$text\" | base64 -w0 2>/dev/null || printf %s \"$text\" | base64); "
                "    i_b64=$(printf %s \"$menu_items\" | base64 -w0 2>/dev/null || printf %s \"$menu_items\" | base64); "
                "    echo '[BUA] Emitting marker with resp file:' \"$resp_file\" >&9; "
                "    echo __BUA_DIALOG__ type=$dtype title_b64=$t_b64 text_b64=$m_b64 items_b64=$i_b64 resp=$resp_file >&9; "
                "  else "
                "    echo __BUA_DIALOG__ type=$dtype title=\"$title\" text=\"$text\" items=\"$menu_items\" resp=$resp_file >&9; "
                "  fi; "
                "  if [ \"$dtype\" = \"infobox\" ]; then "
                "    echo '[BUA] Infobox - continuing immediately' >&9; "
                "    echo 0 > \"$resp_file\"; sleep 0.05; rm -f \"$resp_file\"; return 0; "
                "  fi; "
                # If BUA is gone nobody can answer: count it as closed, No or Cancel
                f"  while [ ! -f \"$resp_file\" ]; do [ -d /proc/{os.getpid()} ] || break; sleep 0.1; done; "
                "  if [ ! -f \"$resp_file\" ]; then [ \"$dtype\" = \"msgbox\" ]; return; fi; "
                "  local result=$(cat \"$resp_file\"); rm -f \"$resp_file\"; "
                "  if [ \"$dtype\" = \"yesno\" ]; then "
                "    if [ \"$result\" = \"0\" ]; then return 0; else return 1; fi; "
                "  elif [ \"$dtype\" = \"menu\" ] || [ \"$dtype\" = \"checklist\" ]; then "
                # Echo result to both fd1 and fd2: fd1 handles normal $() capture,
                # fd2 handles the swapped 3>&1 1>&2 2>&3 pattern some scripts use.
                "    if [ -n \"$result\" ]; then echo \"$result\"; echo \"$result\" >&2; return 0; else return 1; fi; "
                "  else "
                "    return 0; "
                "  fi; "
                "fi; "
                "return 0; }; export -f dialog; "
            )

        # Wrap curl to intercept ES refresh calls (curl http://127.0.0.1:1234/reloadgames)
        es_wrap = (
            "function curl(){ "
            "if echo \"$@\" | grep -q '127.0.0.1:1234/reloadgames'; then "
            "echo '[BUA] Deferring ES refresh until batch complete'; return 0; "
            "else command curl \"$@\"; fi; }; "
            "export -f curl; "
        )

        # Wrap batocera-save-overlay to suppress reboot prompts
        overlay_wrap = (
            "function batocera-save-overlay(){ "
            "echo '[BUA] Saving overlay...'; "
            "command batocera-save-overlay \"$@\" 2>&1 | grep -v 'reboot'; "
            "return 0; }; "
            "export -f batocera-save-overlay; "
        )

        # Wrap whiptail, zenity, and other dialog tools to auto-answer prompts
        # This prevents installers from opening interactive windows that require manual exit
        interactive_wrap = (
            "function whiptail(){ "
            "echo '[BUA] Auto-answering whiptail dialog'; "
            "return 0; }; "
            "export -f whiptail; "
            "function zenity(){ "
            "echo '[BUA] Auto-answering zenity dialog'; "
            "return 0; }; "
            "export -f zenity; "
            "function kdialog(){ "
            "echo '[BUA] Auto-answering kdialog'; "
            "return 0; }; "
            "export -f kdialog; "
            "function xdialog(){ "
            "echo '[BUA] Auto-answering xdialog'; "
            "return 0; }; "
            "export -f xdialog; "
        )

        # Wrap dangerous system commands that installers shouldn't call.
        # This shell snippet is injected before running installer scripts.
        system_wrap = r"""\
# Create a temporary shim dir and small killall/pkill wrappers
REAL_KILLALL=$(command -v killall || echo /usr/bin/killall)
REAL_PKILL=$(command -v pkill || echo /usr/bin/pkill)
BUA_TMPBIN=$(mktemp -d /tmp/bua_bin.XXXX)

printf '%s\n' '#!/bin/sh' "REAL=$REAL_KILLALL" \
  'echo "$(date --iso-8601=seconds) [BUA-SHIM] killall $$ $PPID: \"$@\" PATH=\"$PATH\"" >> /tmp/bua_killall.log' \
  'for arg in "$@"; do' \
  '  if [ "$arg" = "emulationstation" ] || [ "$arg" = "pcmanfm" ]; then' \
  '   echo "[BUA] Blocked killall for critical process: \"$arg\""' \
  '    if [ "$arg" = "emulationstation" ]; then touch /tmp/bua_killall_es_deferred; fi' \
  '    exit 0' \
  '  fi' \
  'done' \
  'exec "$REAL" "$@"' > "$BUA_TMPBIN/killall"

printf '%s\n' '#!/bin/sh' "REAL=$REAL_PKILL" \
  'echo "$(date --iso-8601=seconds) [BUA-SHIM] pkill $$ $PPID: \"$@\" PATH=\"$PATH\"" >> /tmp/bua_killall.log' \
  'for arg in "$@"; do' \
  '  if [ "$arg" = "emulationstation" ] || [ "$arg" = "pcmanfm" ]; then' \
  '    echo "[BUA] Blocked pkill for critical process: \"$arg\""' \
  '    if [ "$arg" = "emulationstation" ]; then touch /tmp/bua_killall_es_deferred; fi' \
  '    exit 0' \
  '  fi' \
  'done' \
  'exec "$REAL" "$@"' > "$BUA_TMPBIN/pkill"

chmod +x "$BUA_TMPBIN/killall" "$BUA_TMPBIN/pkill"

# Ensure we remove the temporary shim dir when the injected subshell exits
trap 'rm -rf "$BUA_TMPBIN"' EXIT

# Prepend our shim to PATH so child processes resolve it first
export PATH="$BUA_TMPBIN:$PATH"

# Also provide a harmless desktop function for sourced scripts
desktop() { echo "[BUA] Blocked desktop mode switch during installation"; return 0; }
export -f desktop
"""

        # Add debug markers to track execution
        debug_start = f"echo '[BUA] Starting installation: {name}'; "
        debug_end = "; echo '[BUA] Installation finished'"
        # Jobs end with the script's own exit code, so a failed install or
        # update isn't saved as done, and a cancelled or failed uninstall
        # stays in the history
        exit_rc = "; exit $bua_rc"
        # Optional updater package: may add shell setup or swap the command
        cmd, hook_wrap = run_wrap_install_hooks(name, cmd)

        # "curl ... | sh" installers: downloaded the same way, then run by sh.
        # Piped, a failed download would leave sh nothing to run, a success.
        piped_sh = re.match(r"\s*curl\s[^|]*\|\s*sh(?:\s+-s)?(?:\s+--)?(?P<args>(?:\s[^|;&]*)?)$", cmd)

        # Special handling for curl | bash commands - inject wrappers into the piped script
        if piped_sh or ("curl" in cmd and "|" in cmd and "bash" in cmd):
            # Download script to temp file, prepend wrappers, then execute
            # This ensures the dialog wrapper is available to the downloaded script
            parts = cmd.split("|", 1)
            if len(parts) == 2:
                curl_part = parts[0].strip()
                # Arguments for the script: curl ... | bash -s -- <args>
                script_args = (piped_sh.group("args") if piped_sh else
                               re.sub(r"^\s*bash(\s+-s)?(\s+--)?", "", parts[1])).strip()
                run_script = "sh" if piped_sh else "source"
                wrapper_code = f"{dialog_wrap}{es_wrap}{overlay_wrap}{interactive_wrap}{system_wrap}{hook_wrap}"
                cmd = (
                    f"{debug_start}"
                    f"TMPSCRIPT=$(mktemp); "
                    # A failed download fails the job (an empty script would "succeed")
                    f"{download_with_retries(curl_part)}if [ -s \"$TMPSCRIPT\" ]; then "
                    f"( {wrapper_code} {run_script} \"$TMPSCRIPT\" {script_args}); bua_rc=$?; "
                    f"else echo '[BUA] Could not download the installer.'; bua_rc=1; fi; "
                    f"rm -f \"$TMPSCRIPT\""
                    f"{debug_end}{exit_rc}"
                )
            else:
                cmd = f"{dialog_wrap}{es_wrap}{overlay_wrap}{interactive_wrap}{system_wrap}{hook_wrap}{debug_start}{cmd}; bua_rc=$?{debug_end}{exit_rc}"
        else:
            cmd = f"{dialog_wrap}{es_wrap}{overlay_wrap}{interactive_wrap}{system_wrap}{hook_wrap}{debug_start}{cmd}; bua_rc=$?{debug_end}{exit_rc}"

        self.runner.run(cmd)
        self.started = True

    def cancel(self):
        """B: stop the running job and leave. The hooks still hear that it
        ended, so the Updater puts back what the job dropped from the Ports
        list (favorites, play counts)."""
        running = self.started and not self.all_finished
        self.runner.kill()
        if running:
            try:   # let it stop writing first
                self.runner.proc.wait(timeout=2)
            except Exception:
                pass
            run_hooks("job_finished", self.jobs[self.current][0], False)
        pop_screen()

    def ask_cancel(self):
        """B/Back: leave, asking first while a job is still running."""
        if not self.started or self.all_finished:
            self.cancel()
            return

        def stop():
            # It may have ended while the question was open
            if not self.all_finished and not self.runner.done:
                self.cancel()

        push_screen(ConfirmDialog(t("stop_job_title"),
                                  [job_label(self.jobs[self.current][0]), "", t("stop_job_message")],
                                  stop, lambda: None))

    def handle(self, events):
        for e in events:
            if e.type == pygame.QUIT:
                clean_exit(0)
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    self.ask_cancel(); return
                if e.key == pygame.K_x:  # X to toggle log view
                    self.show_log = not self.show_log
            if e.type == pygame.JOYBUTTONDOWN:
                if e.button in (BTN_B, BTN_BACK):  # B/Back
                    self.ask_cancel(); return
                if e.button in (BTN_A, BTN_START):  # A/Start to continue
                    if self.all_finished:
                        pop_screen(); return
                if e.button in (BTN_X,):  # X button to toggle log
                    self.show_log = not self.show_log

    def update(self):
        if self.all_finished:
            return

        # Check if a menu selection is requested
        if not self.runner.done and self.runner.menu_request and not self.runner.menu_response:
            menu_data = self.runner.menu_request

            def on_select(key):
                self.runner.menu_response = key
                # Send the response to the script via stdin
                if self.runner.proc and self.runner.proc.stdin:
                    try:
                        self.runner.proc.stdin.write(f"{key}\n")
                        self.runner.proc.stdin.flush()
                    except Exception as e:
                        print(f"Error sending menu response: {e}")

            push_screen(MenuSelectionDialog(
                title=menu_data["title"],
                options=menu_data["options"],
                callback=on_select
            ))
            # Clear the request so we don't show it again
            self.runner.menu_request = None

        # Check if URLs have been detected during installation (e.g., auth links)
        if not self.runner.done and not self.runner.url_shown and self.runner.detected_urls:
            # Show URLs in a dialog while installation is still running
            job_name = self.jobs[self.current][0]
            push_screen(InfoDialog(title=job_name, message=self.runner.detected_urls[-10:]))
            self.runner.url_shown = True

        # Check if msgbox/infobox is requested (use InfoDialog for these)
        if not self.runner.done and self.runner.last_dialog_type in ("msgbox", "infobox") and self.runner.last_dialog_resp_file:
            title = self.runner.last_dialog_title or ""
            text = self.runner.last_dialog_text or ""
            resp_file = self.runner.last_dialog_resp_file

            # An infobox's script doesn't wait for an answer
            wants_answer = self.runner.last_dialog_type == "msgbox"

            def on_close_msgbox():
                if not wants_answer:
                    return
                # Write "0" to response file when user closes msgbox
                try:
                    with open(resp_file, "w") as f:
                        f.write("0")
                except Exception as e:
                    print(f"Error writing msgbox response: {e}")

            push_screen(InfoDialog(title=title, message=text.split("\n"), on_close=on_close_msgbox))

            # Clear the dialog so we don't show it again
            self.runner.last_dialog_type = None
            self.runner.last_dialog_title = None
            self.runner.last_dialog_text = None
            self.runner.last_dialog_resp_file = None

        # Check if an interactive dialog (yesno/menu/checklist) is requested
        elif not self.runner.done and self.runner.last_dialog_type in ("yesno", "menu", "checklist") and self.runner.last_dialog_resp_file:
            dtype = self.runner.last_dialog_type
            title = self.runner.last_dialog_title or ""
            text = self.runner.last_dialog_text or ""
            items = self.runner.last_dialog_items
            resp_file = self.runner.last_dialog_resp_file

            # Show interactive dialog
            push_screen(InteractiveDialog(dtype, title, text, items, resp_file))

            # Clear the dialog so we don't show it again
            self.runner.last_dialog_type = None
            self.runner.last_dialog_title = None
            self.runner.last_dialog_text = None
            self.runner.last_dialog_resp_file = None

        if not self.started:
            self.start_next()
        else:
            if self.runner.done:
                # Record result
                rc = self.runner.returncode
                success = rc == 0
                self.job_results.append(success)

                # Save to history
                job_name = self.jobs[self.current][0]
                # Check if this is an uninstall job
                if "(Uninstall)" in job_name:
                    # Remove from history if uninstall succeeded
                    if success:
                        # Extract app name (remove " (Uninstall)" suffix)
                        app_name = job_name.replace(" (Uninstall)", "")
                        mark_uninstalled(app_name)
                elif job_name != t("doctor"):
                    # Regular install - mark as installed (BUA Doctor is a
                    # check-up run from the main screen, not an add-on)
                    mark_installed(job_name, success)
                run_hooks("job_finished", job_name, success)
                # If the installer emitted a dialog message, show it as an in-app message box
                if self.runner.last_dialog_title or self.runner.last_dialog_text:
                    title = self.runner.last_dialog_title or job_name
                    text = self.runner.last_dialog_text or ""
                    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
                    push_screen(InfoDialog(title=title, message=lines))
                # If installation succeeded and output contains URLs, show them
                elif success:
                    # Look for URLs in the last 20 lines of output
                    url_lines = []
                    for line in self.runner.lines[-20:]:
                        # BUA's own log lines don't count: its dialog shim
                        # logs each dialog it shows ("[BUA] Dialog called
                        # with: ..."), and a link in a dialog was already
                        # shown in that dialog.
                        if line.lstrip().startswith("[BUA]"):
                            continue
                        # Detect http/https URLs
                        if "http://" in line or "https://" in line:
                            url_lines.append(line.strip())
                    # If we found URLs, show them in a dialog
                    if url_lines:
                        push_screen(InfoDialog(title=job_name, message=url_lines))
                # Refresh top-level menu stats after every install
                try:
                    for _s in SCREENS:
                        if isinstance(_s, MenuScreen):
                            _s.stats = _s.calculate_stats()
                except Exception:
                    pass
                
                self.current += 1
                self.started = False
                if self.current < len(self.jobs):
                    pass  # Continue to next job
                else:
                    self.all_finished = True

    def draw(self):
        draw_background(screen)
        f = UI_FONTS
        margin = S(48)

        # The installer's output
        if self.show_log:
            top = draw_screen_header(t("installation_log"))
            draw_footer(screen, f"X={t('hint_hide_log')} | B={t('hint_return')}")
            log_rect = pygame.Rect(margin, top, W - 2 * margin, H - S(54) - S(16) - top)
            draw_tile(screen, log_rect, radius=S(14), fill=FIELD)
            line_h = f["small"].get_height() + S(4)
            rows = max(1, (log_rect.h - S(24)) // line_h)
            with self.runner.lock:
                recent = self.runner.lines[-rows:]
            # Wrap long lines (errors, paths) instead of cutting them off,
            # and show the newest rows that fit
            view = []
            for ln in recent:
                if f["small"].size(ln)[0] <= log_rect.w - S(32):
                    view.append(ln)
                else:
                    view.extend(wrap(ln, log_rect.w - S(32), f["small"]))
            y = log_rect.y + S(12)
            for ln in view[-rows:]:
                draw_text(screen, ln, f["small"], TEXT_SOFT, (log_rect.x + S(16), y))
                y += line_h
            return

        total_jobs = len(self.jobs)
        completed = len(self.job_results)
        success_count = sum(self.job_results) if self.job_results else 0
        fail_count = completed - success_count
        if self.started and not self.runner.done:
            name = self.jobs[self.current][0]
            status_text = f"{job_verb(name)} {completed + 1} / {total_jobs}: {job_label(name)}"
        elif self.all_finished:
            if fail_count and not success_count:
                status_text = t("failed")
            elif fail_count:
                status_text = f"{success_count} {t('succeeded')}, {fail_count} {t('failed')}"
            elif all(name.endswith(UNINSTALL_SUFFIX) for name, _cmd in self.jobs):
                status_text = t("completed")
            else:
                status_text = t("all_complete")
        else:
            status_text = t("preparing")
        top = draw_screen_header(self.title, status_text)
        if self.started and not self.runner.done:
            draw_spinner(screen, (W - margin - S(16), S(28) + S(18)), S(16), ACCENT)
        draw_footer(screen, f"X={t('hint_view_log')} | B={t('hint_return')}")

        # The running job's own progress: a percentage in its newest line
        # (curl, wget), kept at its highest so the bar never goes back.
        # A download fills 90% of the job's share of the bar; the rest
        # fills when the job ends, since it still has to unpack and set up.
        running = self.started and not self.runner.done and not self.all_finished
        job_frac, job_line = job_progress(self.runner) if running else (None, "")
        if job_frac is not None:
            self.job_best[self.current] = max(job_frac, self.job_best.get(self.current, 0.0))
        job_best = self.job_best.get(self.current) if running else None
        target = (completed + 0.9 * (job_best or 0.0)) / total_jobs if total_jobs else 0.0
        if self.all_finished:
            self.bar_shown = target
        else:
            self.bar_shown = max(self.bar_shown, self.bar_shown + (target - self.bar_shown) * 0.15)

        # Overall progress
        summary = f"{t('completed')}: {completed}/{total_jobs}"
        if fail_count > 0:
            summary += f" ({success_count} {t('succeeded')}, {fail_count} {t('failed')})"
        draw_text(screen, summary, f["small"], MUTED, (margin, top - S(12)))
        if job_best is not None or (total_jobs > 1 and completed):
            pct = f["small"].render(f"{int(self.bar_shown * 100)}%", True, FG)
            screen.blit(pct, (W - margin - pct.get_width(), top - S(12)))
        bar = pygame.Rect(margin, top + f["small"].get_height(), W - 2 * margin, S(6))
        pygame.draw.rect(screen, CARD_HI, bar, border_radius=bar.h // 2)
        if total_jobs and self.bar_shown > 0:
            done = bar.copy()
            done.w = max(bar.h, int(bar.w * self.bar_shown))
            pygame.draw.rect(screen, SUCCESS if not fail_count else (240, 184, 80), done, border_radius=bar.h // 2)

        # One row per job, keeping the current one in view
        pitch, row_h = S(70), S(60)
        list_top = bar.bottom + S(24)
        focus = self.current if self.started else 0
        first, rows = list_window(total_jobs, focus, list_top, pitch)
        badge_r = S(13)
        for i in range(first, min(total_jobs, first + rows)):
            name, _cmd = self.jobs[i]
            rect = pygame.Rect(margin, list_top + (i - first) * pitch, W - 2 * margin, row_h)
            badge = (rect.x + S(22) + badge_r, rect.centery)
            text_right = rect.right - S(20)
            if i < completed:
                ok = self.job_results[i]
                status_color = SUCCESS if ok else (232, 92, 92)
                status = t("completed") if ok else t("failed")
                draw_tile(screen, rect, radius=S(12))
                (draw_check_badge if ok else draw_cross_badge)(screen, badge, badge_r, status_color)
            elif i == self.current and self.started:
                status_color = (240, 184, 80)
                status = job_verb(name)
                draw_tile(screen, rect, True, radius=S(12), accent=status_color)
                draw_spinner(screen, badge, badge_r, status_color)
                # Show that the job is moving: its percentage while it prints
                # one, else its newest line (e.g. unpacking after a download)
                if job_frac is not None:
                    status += f"  {int(job_best * 100)}%"
                elif job_line:
                    status += f"  ·  {job_line}"
                if job_best is not None:
                    job_bar = pygame.Rect(0, 0, min(S(260), rect.w // 4), S(6))
                    job_bar.midright = (rect.right - S(24), rect.centery)
                    text_right = job_bar.x - S(20)
                    pygame.draw.rect(screen, CARD, job_bar, border_radius=job_bar.h // 2)
                    job_bar.w = max(job_bar.h, int(job_bar.w * job_best))
                    pygame.draw.rect(screen, status_color, job_bar, border_radius=job_bar.h // 2)
            else:
                status_color = MUTED
                status = t("queued")
                draw_tile(screen, rect, radius=S(12))
                pygame.draw.circle(screen, MUTED, badge, badge_r, max(2, S(2)))
            x = badge[0] + badge_r + S(18)
            y = rect.centery - (f["tile"].get_height() + f["small"].get_height() + S(2)) // 2
            draw_text(screen, fit_text(job_label(name), f["tile"], text_right - x), f["tile"], FG, (x, y))
            draw_text(screen, fit_text(status, f["small"], text_right - x), f["small"], status_color,
                      (x, y + f["tile"].get_height() + S(2)))

        remaining_below = total_jobs - (first + rows)
        if remaining_below > 0:
            draw_text(screen, t("and_more_items").format(count=remaining_below), f["small"], MUTED,
                      (margin, list_top + rows * pitch))


# ------------------------------
# Updater Screen
# ------------------------------

def parse_github_raw_url(cmd: str):
    """Extract (owner, repo, branch, path) from a GitHub raw URL inside a shell cmd.
    Supports both github.com/.../raw/... and raw.githubusercontent.com forms.
    Returns None if cannot parse.
    """
    try:
        # Find first URL-looking token
        parts = cmd.split()
        url = None
        for p in parts:
            if p.startswith("http://") or p.startswith("https://"):
                url = p
                break
        if not url:
            return None
        u = urlparse(url)
        if u.netloc == "github.com":
            # /{owner}/{repo}/raw/{branch}/{path...}
            # or /{owner}/{repo}/raw/refs/heads/{branch}/{path}
            seg = [s for s in u.path.split("/") if s]
            if len(seg) >= 5 and seg[2] == "raw":
                owner, repo = seg[0], seg[1]
                if seg[3] == "refs" and len(seg) >= 7 and seg[4] == "heads":
                    branch = seg[5]
                    path = "/".join(seg[6:])
                else:
                    branch = seg[3]
                    path = "/".join(seg[4:])
                return owner, repo, branch, path
        if u.netloc == "raw.githubusercontent.com":
            # /{owner}/{repo}/{branch}/{path...}
            seg = [s for s in u.path.split("/") if s]
            if len(seg) >= 4:
                owner, repo, branch = seg[0], seg[1], seg[2]
                # refs/heads/<branch>
                if branch == "refs" and len(seg) >= 5 and seg[3] == "heads":
                    branch = seg[4]
                    path = "/".join(seg[5:])
                else:
                    path = "/".join(seg[3:])
                return owner, repo, branch, path
    except Exception:
        return None
    return None


# Cache for SCRIPT_DATES.md content
_SCRIPT_DATES_CACHE: Dict[str, str] | None = None

def get_script_dates() -> Dict[str, str]:
    """Fetch and parse SCRIPT_DATES.md, returning a dict of {path: date_string}"""
    global _SCRIPT_DATES_CACHE

    if _SCRIPT_DATES_CACHE is not None:
        return _SCRIPT_DATES_CACHE

    _SCRIPT_DATES_CACHE = {}
    try:
        script_dates_url = "https://raw.githubusercontent.com/batocera-unofficial-addons/batocera-unofficial-addons/main/SCRIPT_DATES.md"
        req = urllib.request.Request(script_dates_url, headers={"User-Agent": "BUA-Updater"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            content = resp.read().decode("utf-8", "ignore")
            # Parse markdown table format: | `path/to/file.sh` | YYYY-MM-DD |
            for line in content.splitlines():
                line = line.strip()
                if not line.startswith("|") or line.count("|") < 3:
                    continue
                parts = [p.strip() for p in line.split("|")]
                if len(parts) >= 3:
                    # parts[0] is empty (before first |)
                    # parts[1] is the path wrapped in backticks
                    # parts[2] is the date
                    file_path = parts[1].strip("`").strip()
                    date_str = parts[2].strip()
                    # Skip header rows and separator rows
                    if file_path and date_str and date_str != "N/A" and not file_path.startswith("-") and file_path != "File":
                        _SCRIPT_DATES_CACHE[file_path] = date_str
    except Exception:
        pass

    return _SCRIPT_DATES_CACHE


_script_dates_thread: threading.Thread | None = None


def script_date(app: str) -> str:
    """The date the app's install script last changed (from SCRIPT_DATES.md),
    or "" when it's unknown. The list is fetched in the background the first
    time, so drawing never waits for it."""
    global _script_dates_thread
    if _SCRIPT_DATES_CACHE is None:
        if _script_dates_thread is None:
            _script_dates_thread = threading.Thread(target=get_script_dates, daemon=True)
            _script_dates_thread.start()
        return ""
    parsed = parse_github_raw_url(APPS.get(app, ""))
    return _SCRIPT_DATES_CACHE.get(parsed[3], "")[:10] if parsed else ""


def github_latest_commit_date(owner: str, repo: str, branch: str, path: str) -> float | None:
    """Return epoch seconds of the latest commit date for a file path on a branch.

    Uses SCRIPT_DATES.md instead of GitHub API for better performance and reliability.
    """
    try:
        dates_dict = get_script_dates()
        date_str = dates_dict.get(path)

        if not date_str:
            return None

        # Parse ISO format: "2025-11-27 20:52:39 +0000"
        # Split to get just the datetime part without timezone
        date_parts = date_str.rsplit(' ', 1)[0]  # Remove timezone offset
        dt = datetime.strptime(date_parts, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        return None


# ------------------------------
# Uninstall BUA
# ------------------------------

# Runs "bua uninstall --ignore-warning" with the newest bua command from the
# repo, so it also works on installs made before the command existed: every
# installed app's uninstaller, then app/uninstall.sh for BUA itself.
BUA_UNINSTALL_CMD = (
    "BUA_CLI=$(mktemp); "
    f"curl -fsSL -o \"$BUA_CLI\" {BUA_BASE_URL}/app/bua_cli.py "
    "&& python3 \"$BUA_CLI\" uninstall --ignore-warning; "
    "rm -f \"$BUA_CLI\""
)
# Files app/uninstall.sh removes; if either is left, the uninstall failed.
BUA_UNINSTALL_CHECK = ["/userdata/roms/ports/bua.sh", "/userdata/system/services/symlink_manager"]

KONAMI_CODE = ["UP", "UP", "DOWN", "DOWN", "LEFT", "RIGHT", "LEFT", "RIGHT", "B", "A", "START"]
KONAMI_SECONDS = 10
KONAMI_ARROWS = {"UP": "↑", "DOWN": "↓", "LEFT": "←", "RIGHT": "→"}
BUA_UNINSTALL_RED = (255, 100, 100)


class BuaUninstallInfoScreen(InfoDialog):
    """Says what uninstalling BUA does. A or Start goes on to the code
    screen, B goes back to Settings."""
    border_color = BUA_UNINSTALL_RED

    def __init__(self):
        super().__init__(t("uninstall_bua"), t("uninstall_bua_info").split("\n"))

    def handle(self, events):
        for e in events:
            if e.type == pygame.QUIT:
                clean_exit(0)
            if e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    push_screen(KonamiCodeScreen()); return
                if e.key == pygame.K_ESCAPE:
                    pop_screen(); return
            if e.type == pygame.JOYBUTTONDOWN:
                if e.button in (BTN_A, BTN_START):
                    push_screen(KonamiCodeScreen()); return
                if e.button == BTN_B:
                    pop_screen(); return

    def draw(self):
        super().draw()
        draw_hints_line(screen, f"A={t('hint_confirm')} | B={t('hint_return')}", FONT_SMALL, ACCENT, (40, 30))


class KonamiCodeScreen(BaseScreen):
    """The last step before uninstalling BUA: the Konami code within
    KONAMI_SECONDS, or it goes back to the info screen. A wrong button
    starts the code over (a wrong Up counts as the first step); the time
    keeps running."""
    def __init__(self):
        self.progress = 0
        self.started_at = pygame.time.get_ticks()
        self.finished = False

    def _presses(self, events) -> List[str]:
        presses = []
        analog_v, analog_h = process_analog_navigation(events)
        if analog_v:
            presses.append("UP" if analog_v == -1 else "DOWN")
        if analog_h:
            presses.append("LEFT" if analog_h == -1 else "RIGHT")
        keys = {
            pygame.K_UP: "UP", pygame.K_DOWN: "DOWN", pygame.K_LEFT: "LEFT", pygame.K_RIGHT: "RIGHT",
            # Keyboard B/A/Start as the app shows them (Esc/Enter/Space), or the letters
            pygame.K_ESCAPE: "B", pygame.K_b: "B",
            pygame.K_RETURN: "A", pygame.K_KP_ENTER: "A", pygame.K_a: "A",
            pygame.K_SPACE: "START",
        }
        for e in events:
            if e.type == pygame.QUIT:
                clean_exit(0)
            if e.type == pygame.KEYDOWN:
                presses.append(keys.get(e.key, "OTHER"))
            if e.type == pygame.JOYHATMOTION:
                x, y = e.value
                if y == 1:
                    presses.append("UP")
                elif y == -1:
                    presses.append("DOWN")
                elif x == -1:
                    presses.append("LEFT")
                elif x == 1:
                    presses.append("RIGHT")
            if e.type == pygame.JOYBUTTONDOWN:
                if e.button == BTN_A:
                    presses.append("A")
                elif e.button == BTN_B:
                    presses.append("B")
                elif e.button == BTN_START:
                    presses.append("START")
                else:
                    presses.append("OTHER")
        return presses

    def handle(self, events):
        for press in self._presses(events):
            if press == KONAMI_CODE[self.progress]:
                self.progress += 1
                if self.progress == len(KONAMI_CODE):
                    self.finished = True
                    pop_screen()  # this screen
                    pop_screen()  # the info screen
                    push_screen(BuaUninstallRunScreen())
                    return
            else:
                self.progress = 1 if press == KONAMI_CODE[0] else 0

    def seconds_left(self) -> int:
        elapsed = pygame.time.get_ticks() - self.started_at
        return max(0, KONAMI_SECONDS - elapsed // 1000)

    def update(self):
        if self.finished:
            return
        if pygame.time.get_ticks() - self.started_at >= KONAMI_SECONDS * 1000:
            self.finished = True
            pop_screen()

    def _step_surface(self, step: str, color) -> pygame.Surface:
        """An arrow, or the B/A/Start button the way the app draws it for
        the current controller (icon, keyboard key or text)."""
        if step in KONAMI_ARROWS:
            return FONT_BIG.render(KONAMI_ARROWS[step], True, color)
        if PAD_STYLE == "keyboard":
            return FONT.render(KEYBOARD_HINT_MAP.get(step, step), True, color)
        mapped = STYLE_ICON_MAP.get(PAD_STYLE, STYLE_ICON_MAP["generic"]).get(step, step)
        icon = BUTTON_ICONS.get(mapped) or BUTTON_ICONS.get(step)
        if icon is not None:
            h = FONT_BIG.get_height()
            w = max(1, int(icon.get_width() * (h / (icon.get_height() or 1))))
            return _scale_and_style_icon(icon, w, h)
        return FONT.render(step.capitalize(), True, color)

    def draw(self):
        draw_background(screen)
        overlay = pygame.Surface((W, H))
        overlay.set_alpha(180)
        overlay.fill(BG)
        screen.blit(overlay, (0, 0))

        dialog_w = min(W - S(120), S(900))
        dialog_h = min(H - S(120), S(380))
        dialog_x = (W - dialog_w) // 2
        dialog_y = (H - dialog_h) // 2
        dialog_rect = pygame.Rect(dialog_x, dialog_y, dialog_w, dialog_h)
        pygame.draw.rect(screen, CARD, dialog_rect, border_radius=15)
        pygame.draw.rect(screen, BUA_UNINSTALL_RED, dialog_rect, width=3, border_radius=15)

        draw_text(screen, t("uninstall_bua"), FONT_BIG, FG, (dialog_x + S(30), dialog_y + S(30)))
        y = dialog_y + S(90)
        for ln in wrap(t("uninstall_bua_code"), dialog_w - S(60), FONT):
            draw_text(screen, ln, FONT, FG, (dialog_x + S(30), y))
            y += S(30)

        # The code, with the steps entered so far highlighted
        steps = [self._step_surface(step, ON_ACCENT if i < self.progress else MUTED)
                 for i, step in enumerate(KONAMI_CODE)]
        gap = S(10)
        row_h = max(s.get_height() for s in steps)
        cells = [max(s.get_width() + S(12), row_h) for s in steps]
        x = dialog_x + (dialog_w - sum(cells) - gap * (len(steps) - 1)) // 2
        y += S(30)
        for i, (surf, cell_w) in enumerate(zip(steps, cells)):
            if i < self.progress:
                box = pygame.Rect(x, y - S(4), cell_w, row_h + S(8))
                pygame.draw.rect(screen, ACCENT, box, border_radius=6)
            screen.blit(surf, (x + (cell_w - surf.get_width()) // 2, y + (row_h - surf.get_height()) // 2))
            x += cell_w + gap

        left = t("uninstall_bua_time_left").format(seconds=self.seconds_left())
        draw_text(screen, left, FONT, MUTED, (dialog_x + S(30), dialog_y + dialog_h - S(50)))


class BuaUninstallRunScreen(RunListScreen):
    """Runs the BUA uninstall, which can't be stopped or left while it runs.
    When BUA is gone, BUA closes after OK. When the uninstall failed, it says
    so; the log is on this screen (X), and B then goes back to Settings."""
    def __init__(self):
        super().__init__([("BUA (Uninstall)", BUA_UNINSTALL_CMD)], title=t("uninstall_bua"))
        self.reported = False

    def handle(self, events):
        if self.all_finished:
            return super().handle(events)
        # Only the log view works while it runs; B does nothing, and Back
        # doesn't open Settings here (see the main loop).
        for e in events:
            if e.type == pygame.QUIT:
                clean_exit(0)
            if (e.type == pygame.KEYDOWN and e.key == pygame.K_x) or \
               (e.type == pygame.JOYBUTTONDOWN and e.button == BTN_X):
                self.show_log = not self.show_log

    def update(self):
        super().update()
        if self.all_finished and not self.reported:
            self.reported = True
            if any(os.path.exists(p) for p in BUA_UNINSTALL_CHECK):
                push_screen(InfoDialog(t("uninstall_bua"), [t("uninstall_bua_failed")]))
            else:
                push_screen(InfoDialog(t("uninstall_bua"), [t("uninstall_bua_done")],
                                       on_close=lambda: clean_exit(0)))


# Global GitHub cache that persists across UpdaterScreen instances
# This prevents "unknown API error" when re-entering the updater
GITHUB_CACHE: Dict[str, tuple] = {}  # {app: (status, needs_update, detail)}


class UpdaterScreen(BaseScreen):
    def __init__(self):
        global _SCRIPT_DATES_CACHE
        # Invalidate SCRIPT_DATES cache on each updater screen entry to get fresh data
        _SCRIPT_DATES_CACHE = None

        self.items: List[Tuple[str, str, bool, str]] = []  # (app, status_text, needs_update, detail)
        self.idx = 0
        self.selected: Dict[str, bool] = {}
        self.loading = True
        self.error: str | None = None
        self.needs_rescan = False
        threading.Thread(target=self._scan, daemon=True).start()

    def _scan(self, use_cache=False):
        try:
            # Get apps from JSON history
            json_installed = [k for k in APPS.keys() if is_installed(k)]

            # Scan directory for apps not in JSON (returns dict: app_name -> mtime)
            dir_installed_dict = scan_installed_addons_directory()

            # Combine both lists, removing duplicates
            installed_apps = list(set(json_installed + list(dir_installed_dict.keys())))
            installed_apps.sort()

            results = []
            for app in installed_apps:
                # If using cache and we have cached data for this app, reuse it
                if use_cache and app in GITHUB_CACHE:
                    status, needs, detail = GITHUB_CACHE[app]
                    results.append((app, status, needs, detail))
                    continue

                # Otherwise, fetch from GitHub API
                cmd = APPS.get(app, "")
                parsed = parse_github_raw_url(cmd)
                last_date_str = get_last_install_date(app)
                last_ts = 0.0
                is_from_directory_only = (last_date_str is None or last_date_str == "")

                if last_date_str:
                    try:
                        last_ts = datetime.strptime(last_date_str, "%Y-%m-%d %H:%M:%S").timestamp()
                    except Exception:
                        last_ts = 0.0
                if parsed:
                    owner, repo, branch, path = parsed
                    remote_ts = github_latest_commit_date(owner, repo, branch, path)
                    if remote_ts is None:
                        status = t("unknown_api_error")
                        needs = False
                        detail = f"{owner}/{repo}:{branch}/{path}"
                    else:
                        if remote_ts > last_ts + 1:  # small skew tolerance
                            status = t("update_available")
                            needs = True
                            detail = time.strftime("%Y-%m-%d %H:%M", time.gmtime(remote_ts))
                        else:
                            # Show special status for directory-only apps with their directory timestamp
                            if is_from_directory_only:
                                status = "Installed (no history)"
                                # Use directory modification time if available
                                dir_mtime = dir_installed_dict.get(app)
                                if dir_mtime:
                                    detail = time.strftime("%Y-%m-%d %H:%M", time.localtime(dir_mtime))
                                else:
                                    detail = ""
                            else:
                                status = t("up_to_date")
                                detail = time.strftime("%Y-%m-%d %H:%M", time.gmtime(remote_ts))
                            needs = False
                else:
                    status = t("unknown_source")
                    needs = False
                    detail = ""

                # Cache the result globally
                GITHUB_CACHE[app] = (status, needs, detail)
                results.append((app, status, needs, detail))

            # Sort: updates first, then by name
            results.sort(key=lambda x: (not x[2], x[0].lower()))
            self.items = results
            self.selected = {app: needs for app, _s, needs, _d in self.items if needs}
        except Exception as e:
            self.error = str(e)
        finally:
            self.loading = False

    def rescan(self, use_cache=True):
        """Trigger a rescan of installed apps (uses cache by default to avoid GitHub API calls)"""
        self.loading = True
        self.items = []
        self.idx = 0
        self.selected = {}
        self.error = None
        threading.Thread(target=lambda: self._scan(use_cache=use_cache), daemon=True).start()

    def handle(self, events):
        # Process analog stick for navigation (arcade cabinet support)
        analog_v, _analog_h = process_analog_navigation(events)
        if not self.loading and self.items:
            if analog_v == 1:  # Down
                self.idx = min(self.idx + 1, len(self.items) - 1)
            elif analog_v == -1:  # Up
                self.idx = max(self.idx - 1, 0)

        for e in events:
            if e.type == pygame.QUIT:
                clean_exit(0)
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    pop_screen(); return
                if e.key in (pygame.K_DOWN,):
                    if not self.loading and self.items:
                        self.idx = min(self.idx + 1, len(self.items)-1)
                if e.key in (pygame.K_UP,):
                    if not self.loading and self.items:
                        self.idx = max(self.idx - 1, 0)
                if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    if not self.loading and self.items:
                        app = self.items[self.idx][0]
                        needs_update = self.items[self.idx][2]
                        if needs_update:
                            # Toggle selection for apps that need updates
                            self.selected[app] = not self.selected.get(app, False)
                if e.key == pygame.K_SPACE:  # Start on keyboard
                    if not self.loading:
                        self.queue_updates()
            if e.type == pygame.JOYHATMOTION:
                _x, y = e.value
                if y == -1:
                    self.idx = min(self.idx + 1, max(0, len(self.items)-1))
                elif y == 1:
                    self.idx = max(self.idx - 1, 0)
            if e.type == pygame.JOYBUTTONDOWN:
                if e.button in (BTN_B, BTN_BACK):  # B/Back
                    pop_screen(); return
                if e.button in (BTN_A,):  # A toggle
                    if not self.loading and self.items:
                        app = self.items[self.idx][0]
                        needs_update = self.items[self.idx][2]
                        if needs_update:
                            # Toggle selection for apps that need updates
                            self.selected[app] = not self.selected.get(app, False)
                if e.button in (BTN_START,):  # Start -> queue updates
                    if not self.loading:
                        self.queue_updates()
                if e.button in (BTN_Y,):  # Y -> uninstall current app
                    if not self.loading and self.items:
                        self.uninstall_app()
                if e.button in (BTN_LB, BTN_RB):  # LB+RB -> uninstall, ignoring warnings
                    other = BTN_RB if e.button == BTN_LB else BTN_LB
                    try:
                        held = pygame.joystick.Joystick(e.joy).get_button(other)
                    except Exception:
                        held = False
                    if held and not self.loading and self.items:
                        self.uninstall_app(ignore_warnings=True)

    def uninstall_app(self, ignore_warnings: bool = False):
        """Uninstall the currently selected app. With ignore_warnings the
        uninstaller gets --ignore-warning and removes it without asking."""
        if self.loading or not self.items:
            return
        app = self.items[self.idx][0]
        cmd = APPS.get(app)
        if not cmd:
            return

        # The uninstall command comes from the app list
        uninstall_cmd = UNINSTALL.get(app)
        if not uninstall_cmd:
            push_screen(InfoDialog(t("uninstall"), [t("uninstall_error")]))
            return
        # Only the repo's own uninstallers (curl ... | bash) get the option;
        # ones that don't support it ignore their arguments
        if ignore_warnings and uninstall_cmd.rstrip().endswith("| bash"):
            uninstall_cmd = f"{uninstall_cmd} -s -- --ignore-warning"

        # Run it like an install, so questions the uninstaller asks with
        # dialog are shown in the app. RunListScreen removes the app from
        # history when an "(Uninstall)" job succeeds.
        self.needs_rescan = True
        push_screen(RunListScreen([(f"{app} (Uninstall)", uninstall_cmd)], title=f"{t('uninstall')}: {app}"))

    def queue_updates(self):
        if self.loading:
            return
        # Get all apps that are selected (either auto-selected on load or manually toggled)
        selected_apps = [app for app in self.selected if self.selected.get(app, False)]
        if not selected_apps:
            push_screen(InfoDialog(t("updater"), [t("nothing_selected_update")]))
            return
        for app in selected_apps:
            cmd = APPS.get(app)
            if cmd:
                item = (app, cmd)
                if item not in INSTALL_QUEUE:
                    INSTALL_QUEUE.append(item)
        pop_screen()  # close updater
        push_screen(QueueScreen())

    def update(self):
        """Check if we need to rescan after returning from uninstall"""
        if self.needs_rescan and not self.loading:
            self.needs_rescan = False
            self.rescan()

    def draw(self):
        draw_background(screen)
        f = UI_FONTS
        margin = S(48)
        top = draw_screen_header(t("updater_title"))
        current_needs = False
        if not self.loading and self.items:
            try:
                current_needs = bool(self.items[self.idx][2])
            except Exception:
                current_needs = False
        hint_parts = []
        if current_needs:
            hint_parts.append(f"A={t('hint_toggle')}")
        hint_parts.append(f"Y={t('hint_uninstall')}")
        hint_parts.append(f"LB+RB={t('hint_uninstall_ignore')}")
        hint_parts.append(f"Start={t('hint_queue')}")
        hint_parts.append(f"B={t('hint_return')}")
        draw_footer(screen, " | ".join(hint_parts))

        if self.loading:
            draw_spinner(screen, (margin + S(14), top + S(14)), S(14), ACCENT)
            draw_text(screen, t("scanning_updates"), f["body"], MUTED, (margin + S(40), top + S(14) - f["body"].get_height() // 2))
            return
        if self.error:
            draw_text(screen, f"{t('error')}: {self.error}", f["body"], (232, 92, 92), (margin, top))
            return
        if not self.items:
            draw_text(screen, t("no_installed"), f["body"], MUTED, (margin, top))
            return

        pitch, row_h = S(70), S(60)
        first, rows = list_window(len(self.items), self.idx, top, pitch)
        for i in range(first, min(len(self.items), first + rows)):
            app, status, needs, detail = self.items[i]
            rect = pygame.Rect(margin, top + (i - first) * pitch, W - 2 * margin, row_h)
            suffix = f" - {detail}" if detail else ""
            draw_app_row(rect, app, i == self.idx, checked=needs and self.selected.get(app, False),
                         subtitle=status + suffix, subtitle_color=ACCENT if needs else MUTED)



class OnScreenKeyboard:
    """Search box and on-screen keyboard, drawn over the dimmed home screen.
    handle() returns a typed character, or BACKSPACE, ENTER or EXIT."""

    ROWS = [
        "1 2 3 4 5 6 7 8 9 0",
        "Q W E R T Y U I O P",
        "A S D F G H J K L",
        "Z X C V B N M",
        "SPACE BACKSPACE ENTER",
    ]
    # Width of the bottom row's keys, in letter keys
    WIDE = {"SPACE": 5, "BACKSPACE": 2, "ENTER": 3}

    def __init__(self):
        self.keys = [key for row in self.ROWS for key in row.split()]
        self.selected = self.keys.index("Q")
        self.rects = []  # key positions from the last draw, for navigation

    def move(self, dx: int, dy: int):
        self.selected = grid_move(self.rects, self.selected, dx, dy)

    def handle(self, events):
        for e in events:
            if e.type == pygame.KEYDOWN:
                # Direct physical keyboard typing support
                if pygame.K_a <= e.key <= pygame.K_z:
                    return chr(e.key - pygame.K_a + ord('A'))
                if pygame.K_0 <= e.key <= pygame.K_9:
                    return chr(e.key - pygame.K_0 + ord('0'))
                if e.key == pygame.K_SPACE:
                    return " "
                if e.key == pygame.K_BACKSPACE:
                    return "BACKSPACE"
                if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    return "ENTER"
                if e.key == pygame.K_ESCAPE:
                    return "EXIT"
                arrows = {pygame.K_UP: (0, -1), pygame.K_DOWN: (0, 1), pygame.K_LEFT: (-1, 0), pygame.K_RIGHT: (1, 0)}
                if e.key in arrows:
                    self.move(*arrows[e.key])
            if e.type == pygame.JOYHATMOTION:
                x, y = e.value
                if x or y:
                    self.move(x, -y)
            if e.type == pygame.JOYBUTTONDOWN:
                if e.button == BTN_A:
                    return self.select_key()
                if e.button == BTN_Y:
                    return "BACKSPACE"
                if e.button == BTN_START:
                    return "ENTER"
                if e.button in (BTN_B, BTN_BACK):
                    return "EXIT"
        return None

    def select_key(self):
        key = self.keys[self.selected]
        return " " if key == "SPACE" else key

    def draw(self, surf, current_text: str = ""):
        f = UI_FONTS
        shade = pygame.Surface((W, H), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 165))
        surf.blit(shade, (0, 0))

        key_w, key_h, gap, pad = S(64), S(54), S(10), S(32)
        cols = max(len(row.split()) for row in self.ROWS)
        keys_w = cols * key_w + (cols - 1) * gap
        field_h = S(64)
        title_h = f["hero"].get_height()
        panel_w = keys_w + 2 * pad
        panel_h = pad + title_h + S(18) + field_h + S(24) + len(self.ROWS) * key_h + (len(self.ROWS) - 1) * gap + pad
        footer_h = S(54)
        panel = pygame.Rect(0, 0, panel_w, panel_h)
        panel.center = (W // 2, max(S(16) + panel_h // 2, (H - footer_h) // 2))
        draw_dialog_panel(panel)

        # Title, and how many add-ons the text matches so far
        x, y = panel.x + pad, panel.y + pad
        isz = S(30)
        draw_icon(surf, "search", (x + isz // 2, y + title_h // 2), isz, ACCENT)
        draw_text(surf, t("search"), f["hero"], FG, (x + isz + S(14), y))
        if current_text.strip():
            count = len(search_apps(current_text))
            img = f["body"].render(f"{t('found')}: {count}", True, FG)
            chip = pygame.Rect(0, 0, img.get_width() + S(28), img.get_height() + S(12))
            chip.midright = (panel.right - pad, y + title_h // 2)
            pygame.draw.rect(surf, SUCCESS if count else CARD_HI, chip, border_radius=chip.h // 2)
            surf.blit(img, img.get_rect(center=chip.center))
        y += title_h + S(18)

        # Search box with a blinking cursor
        field = pygame.Rect(x, y, keys_w, field_h)
        pygame.draw.rect(surf, FIELD, field, border_radius=S(14))
        pygame.draw.rect(surf, ACCENT, field, width=max(2, S(2)), border_radius=S(14))
        fisz = S(26)
        draw_icon(surf, "search", (field.x + S(22) + fisz // 2, field.centery), fisz, MUTED)
        tx = field.x + S(22) + fisz + S(16)
        text_w = field.right - S(22) - tx
        if current_text:
            shown = current_text
            while shown and f["hero"].size(shown)[0] > text_w - S(12):
                shown = shown[1:]  # keep the end of a long text in view
            img = f["hero"].render(shown, True, FG)
        else:
            img = f["hero"].render(fit_text(t("search_placeholder"), f["hero"], text_w), True, TEXT_FAINT)
        surf.blit(img, (tx, field.centery - img.get_height() // 2))
        if pygame.time.get_ticks() // 530 % 2 == 0:
            cx = tx + (img.get_width() + S(3) if current_text else 0)
            ch = f["hero"].get_height()
            pygame.draw.line(surf, ACCENT, (cx, field.centery - ch // 2), (cx, field.centery + ch // 2), max(2, S(2)))
        y += field_h + S(24)

        # Keys, each row centred; the bottom row fills the width
        self.rects = []
        for row in self.ROWS:
            row_keys = row.split()
            widths = [self.WIDE.get(k, 1) * key_w + (self.WIDE.get(k, 1) - 1) * gap for k in row_keys]
            kx = x + (keys_w - sum(widths) - (len(row_keys) - 1) * gap) // 2
            for w in widths:
                self.rects.append(pygame.Rect(kx, y, w, key_h))
                kx += w + gap
            y += key_h + gap
        order = [i for i in range(len(self.keys)) if i != self.selected] + [self.selected]
        for i in order:
            key, rect = self.keys[i], self.rects[i]
            selected = i == self.selected
            if selected:
                rect = rect.inflate(S(6), S(6))
            if key == "ENTER":
                draw_tile(surf, rect, selected, radius=S(10), fill=ACCENT, accent=FG)
            else:
                draw_tile(surf, rect, selected, radius=S(10))
            if key == "BACKSPACE":
                draw_icon(surf, "backspace", rect.center, S(30), ACCENT if selected else FG)
                continue
            if key == "ENTER":
                isz = S(22)
                label = f["tile"].render(t("search"), True, ON_ACCENT)
                lx = rect.centerx - (isz + S(10) + label.get_width()) // 2
                draw_icon(surf, "search", (lx + isz // 2, rect.centery), isz, ON_ACCENT)
                surf.blit(label, (lx + isz + S(10), rect.centery - label.get_height() // 2))
                continue
            text = t("key_space") if key == "SPACE" else key
            label = f["tile"].render(text, True, ACCENT if selected else FG)
            surf.blit(label, label.get_rect(center=rect.center))

        # Cover the home screen's own button bar, then show the keyboard's
        pygame.draw.rect(surf, FOOTER_BG, (0, H - footer_h, W, footer_h))
        draw_footer(surf, f"A={t('hint_type')} | Y={t('hint_delete')} | Start={t('hint_search')} | B={t('hint_cancel')}")


# ------------------------------
# Screen stack helpers and queue
# ------------------------------

SCREENS: List[BaseScreen] = []
INSTALL_QUEUE: List[Tuple[str, str]] = []  # Global queue for installs
SELECTED_APPS: Dict[str, bool] = {}  # Global selections that persist across category navigation

def get_settings_items() -> List[Tuple[str, str]]:
    """Settings items with current language translations"""
    return [
        (t("controller_layout"), t("controller_layout_desc")),
        (t("configure_buttons"), t("configure_buttons_desc")),
        (t("language"), t("language_desc")),
        (t("cards_per_page"), t("cards_per_page_desc")),
        (t("theme"), t("theme_desc")),
        (t("uninstall_bua"), t("uninstall_bua_desc")),
    ]


class SettingsScreen(BaseScreen):
    def __init__(self):
        self.items = get_settings_items()
        self.idx = 0

    def handle(self, events):
        # Process analog stick for navigation (arcade cabinet support)
        analog_v, _analog_h = process_analog_navigation(events)
        if analog_v == 1:  # Down
            self.idx = (self.idx + 1) % len(self.items)
        elif analog_v == -1:  # Up
            self.idx = (self.idx - 1) % len(self.items)

        for e in events:
            if e.type == pygame.QUIT:
                clean_exit(0)
            if e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_ESCAPE,):
                    pop_screen(); return
                if e.key in (pygame.K_DOWN,):
                    self.idx = (self.idx + 1) % len(self.items)
                if e.key in (pygame.K_UP,):
                    self.idx = (self.idx - 1) % len(self.items)
                if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.activate()
            if e.type == pygame.JOYHATMOTION:
                x, y = e.value
                if y == -1:
                    self.idx = (self.idx + 1) % len(self.items)
                elif y == 1:
                    self.idx = (self.idx - 1) % len(self.items)
            if e.type == pygame.JOYBUTTONDOWN:
                if e.button in (BTN_A, BTN_START):
                    self.activate()
                if e.button in (BTN_B, BTN_BACK):
                    pop_screen(); return

    def activate(self):
        name = self.items[self.idx][0]
        if name == t("controller_layout"):
            push_screen(ControllerLayoutScreen())
        elif name == t("configure_buttons"):
            ok = run_manual_button_mapper()
            msg = [t("controller_mapped") if ok else t("mapping_canceled")]
            push_screen(InfoDialog(t("settings_title"), msg))
        elif name == t("language"):
            push_screen(LanguageScreen())
        elif name == t("cards_per_page"):
            push_screen(CardsPerPageScreen())
        elif name == t("theme"):
            push_screen(ThemeScreen())
        elif name == t("uninstall_bua"):
            push_screen(BuaUninstallInfoScreen())

    def draw(self):
        draw_background(screen)
        top = draw_screen_header(t("settings_title"))
        draw_footer(screen, f"A={t('hint_open')} | B={t('hint_return')} | Back={t('hint_close_settings')}")
        icons = {
            t("controller_layout"): "games",
            t("configure_buttons"): "gear",
            t("language"): "globe",
            t("cards_per_page"): "windows",
            t("theme"): "monitor",
            t("uninstall_bua"): "trash",
        }
        pitch, row_h = S(84), S(74)
        first, rows = list_window(len(self.items), self.idx, top, pitch)
        for i in range(first, min(len(self.items), first + rows)):
            name, desc = self.items[i]
            danger = name == t("uninstall_bua")
            rect = pygame.Rect(S(48), top + (i - first) * pitch, W - 2 * S(48), row_h)
            draw_list_row(rect, i == self.idx, name, desc, icon=icons.get(name, ""),
                          accent=BUA_UNINSTALL_RED if danger else None)


class ControllerLayoutScreen(BaseScreen):
    def __init__(self):
        self.options = [
            (t("auto_detected"), "auto"),
            ("Xbox", "xbox"),
            ("PlayStation", "playstation"),
            ("Nintendo", "nintendo"),
            ("Generic", "generic"),
        ]
        style = PAD_STYLE_USER_OVERRIDE if PAD_STYLE_USER_OVERRIDE else "auto"
        self.idx = next((i for i, (_n, v) in enumerate(self.options) if v == style), 0)

    def handle(self, events):
        # Process analog stick for navigation (arcade cabinet support)
        analog_v, _analog_h = process_analog_navigation(events)
        if analog_v == 1:  # Down
            self.idx = (self.idx + 1) % len(self.options)
        elif analog_v == -1:  # Up
            self.idx = (self.idx - 1) % len(self.options)

        for e in events:
            if e.type == pygame.QUIT:
                clean_exit(0)
            if e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_ESCAPE,):
                    pop_screen(); return
                if e.key in (pygame.K_DOWN,):
                    self.idx = (self.idx + 1) % len(self.options)
                if e.key in (pygame.K_UP,):
                    self.idx = (self.idx - 1) % len(self.options)
                if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.apply_choice()
            if e.type == pygame.JOYHATMOTION:
                _x, y = e.value
                if y == -1:
                    self.idx = (self.idx + 1) % len(self.options)
                elif y == 1:
                    self.idx = (self.idx - 1) % len(self.options)
            if e.type == pygame.JOYBUTTONDOWN:
                if e.button in (BTN_A, BTN_START):
                    self.apply_choice()
                if e.button in (BTN_B, BTN_BACK):
                    pop_screen(); return

    def apply_choice(self):
        _label, val = self.options[self.idx]
        set_pad_style_choice(val)
        msg = [f"{t('layout_set_to')} {PAD_STYLE}"]
        push_screen(InfoDialog(t("settings"), msg))

    def draw(self):
        draw_background(screen)
        top = draw_screen_header(t("controller_layout_title"),
                                 f"{t('device')}: {input_style_label()}     {t('current')}: {PAD_STYLE}")
        draw_footer(screen, f"A={t('hint_select')} | B={t('hint_return')} | Back={t('hint_back_settings')}")
        pitch, row_h = S(68), S(58)
        first, rows = list_window(len(self.options), self.idx, top, pitch)
        for i in range(first, min(len(self.options), first + rows)):
            label, _val = self.options[i]
            rect = pygame.Rect(S(48), top + (i - first) * pitch, W - 2 * S(48), row_h)
            draw_list_row(rect, i == self.idx, label)


class LanguageScreen(BaseScreen):
    def __init__(self):
        self.options = get_available_languages()  # List of (name, code, native_name) tuples
        # Find current language index
        self.idx = next((i for i, (_n, code, _native) in enumerate(self.options) if code == CURRENT_LANGUAGE), 0)
        self.scroll_offset = 0

    def handle(self, events):
        # Process analog stick for navigation (arcade cabinet support)
        analog_v, _analog_h = process_analog_navigation(events)
        if analog_v == 1:  # Down
            self.idx = (self.idx + 1) % len(self.options)
            self.adjust_scroll()
        elif analog_v == -1:  # Up
            self.idx = (self.idx - 1) % len(self.options)
            self.adjust_scroll()

        for e in events:
            if e.type == pygame.QUIT:
                clean_exit(0)
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    pop_screen(); return
                if e.key in (pygame.K_DOWN,):
                    self.idx = (self.idx + 1) % len(self.options)
                    self.adjust_scroll()
                if e.key in (pygame.K_UP,):
                    self.idx = (self.idx - 1) % len(self.options)
                    self.adjust_scroll()
                if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.apply_choice()
            if e.type == pygame.JOYHATMOTION:
                _x, y = e.value
                if y == -1:
                    self.idx = (self.idx + 1) % len(self.options)
                    self.adjust_scroll()
                elif y == 1:
                    self.idx = (self.idx - 1) % len(self.options)
                    self.adjust_scroll()
            if e.type == pygame.JOYBUTTONDOWN:
                if e.button in (BTN_A, BTN_START):
                    self.apply_choice()
                if e.button in (BTN_B, BTN_BACK):
                    pop_screen(); return

    def adjust_scroll(self):
        """Adjust scroll offset to keep selected item visible"""
        item_height = 48
        list_h = H - 180
        visible_items = get_visible_items(list_h, item_height)

        if self.idx < self.scroll_offset:
            self.scroll_offset = self.idx
        elif self.idx >= self.scroll_offset + visible_items:
            self.scroll_offset = self.idx - visible_items + 1

        # Clamp scroll offset
        max_scroll = max(0, len(self.options) - visible_items)
        self.scroll_offset = max(0, min(self.scroll_offset, max_scroll))

    def apply_choice(self):
        global CURRENT_LANGUAGE, TRANSLATIONS, TOP_LEVEL
        _name, code, native = self.options[self.idx]

        # Save and load the new language
        save_language(code)

        # Refresh TOP_LEVEL menu with new translations
        TOP_LEVEL = get_top_level()

        # Update all screens in the stack with new translations
        for screen in SCREENS:
            if isinstance(screen, MenuScreen):
                screen.title = t("main_title")
                screen.items = TOP_LEVEL
                # Recalculate stats to update translated strings
                if screen.stats:
                    screen.stats = screen.calculate_stats()
            elif isinstance(screen, SettingsScreen):
                # Refresh settings items with new translations
                screen.items = get_settings_items()

        msg = [f"{t('language')}: {native}"]
        push_screen(InfoDialog(t("settings_title"), msg))

    def draw(self):
        draw_background(screen)
        current_native = next((native for _name, code, native in self.options if code == CURRENT_LANGUAGE), CURRENT_LANGUAGE.upper())
        top = draw_screen_header(t("language"), f"{t('current')}: {current_native}")
        draw_footer(screen, f"A={t('hint_select')} | B={t('hint_return')} | Back={t('hint_back_settings')}")
        pitch, row_h = S(68), S(58)
        first, rows = list_window(len(self.options), self.idx, top, pitch)
        for i in range(first, min(len(self.options), first + rows)):
            _name, code, native = self.options[i]
            rect = pygame.Rect(S(48), top + (i - first) * pitch, W - 2 * S(48), row_h)
            draw_list_row(rect, i == self.idx, native, current=code == CURRENT_LANGUAGE)


class CardsPerPageScreen(BaseScreen):
    def __init__(self):
        # Options for number of cards per page
        self.options = [
            ("Auto", "auto"),
            ("3", "3"),
            ("4", "4"),
            ("5", "5"),
            ("6", "6"),
            ("7", "7"),
            ("8", "8"),
            ("9", "9"),
            ("10", "10"),
        ]
        self.idx = 0
        self.scroll_offset = 0
        # Find current setting
        for i, (label, value) in enumerate(self.options):
            if value == CARDS_PER_PAGE:
                self.idx = i
                break

    def handle(self, events):
        # Process analog stick for navigation (arcade cabinet support)
        analog_v, _analog_h = process_analog_navigation(events)
        if analog_v == 1:  # Down
            self.idx = (self.idx + 1) % len(self.options)
        elif analog_v == -1:  # Up
            self.idx = (self.idx - 1) % len(self.options)

        for e in events:
            if e.type == pygame.QUIT:
                clean_exit(0)
            if e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_ESCAPE,):
                    pop_screen(); return
                if e.key in (pygame.K_DOWN,):
                    self.idx = (self.idx + 1) % len(self.options)
                if e.key in (pygame.K_UP,):
                    self.idx = (self.idx - 1) % len(self.options)
                if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.apply_choice()
            if e.type == pygame.JOYHATMOTION:
                _x, y = e.value
                if y == -1:
                    self.idx = (self.idx + 1) % len(self.options)
                elif y == 1:
                    self.idx = (self.idx - 1) % len(self.options)
            if e.type == pygame.JOYBUTTONDOWN:
                if e.button in (BTN_A, BTN_START):
                    self.apply_choice()
                if e.button in (BTN_B, BTN_BACK):
                    pop_screen(); return

    def apply_choice(self):
        label, value = self.options[self.idx]
        save_cards_per_page(value)
        msg = [f"{t('cards_per_page')}: {label}"]
        push_screen(InfoDialog(t("settings_title"), msg))

    def draw(self):
        draw_background(screen)
        current_label = next((label for label, value in self.options if value == CARDS_PER_PAGE), CARDS_PER_PAGE)
        top = draw_screen_header(t("cards_per_page"), f"{t('current')}: {current_label}")
        draw_footer(screen, f"A={t('hint_select')} | B={t('hint_return')} | Back={t('hint_close_settings')}")
        pitch, row_h = S(68), S(58)
        first, rows = list_window(len(self.options), self.idx, top, pitch)
        self.scroll_offset = first
        for i in range(first, min(len(self.options), first + rows)):
            label, value = self.options[i]
            rect = pygame.Rect(S(48), top + (i - first) * pitch, W - 2 * S(48), row_h)
            draw_list_row(rect, i == self.idx, label, current=value == CARDS_PER_PAGE)


class ThemeScreen(BaseScreen):
    """Settings > Theme. Moving through the list previews each theme; A keeps
    it, B puts the saved one back."""

    def __init__(self):
        self.options = list(THEMES)
        self.saved = THEME
        self.idx = self.options.index(THEME) if THEME in self.options else 0

    def move(self, step: int):
        self.idx = (self.idx + step) % len(self.options)
        apply_theme(self.options[self.idx])

    def leave(self):
        if THEME != self.saved:
            apply_theme(self.saved)
        pop_screen()

    def handle(self, events):
        # Process analog stick for navigation (arcade cabinet support)
        analog_v, _analog_h = process_analog_navigation(events)
        if analog_v in (1, -1):
            self.move(analog_v)

        for e in events:
            if e.type == pygame.QUIT:
                clean_exit(0)
            if e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_ESCAPE,):
                    self.leave(); return
                if e.key in (pygame.K_DOWN,):
                    self.move(1)
                if e.key in (pygame.K_UP,):
                    self.move(-1)
                if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.apply_choice()
            if e.type == pygame.JOYHATMOTION:
                _x, y = e.value
                if y == -1:
                    self.move(1)
                elif y == 1:
                    self.move(-1)
            if e.type == pygame.JOYBUTTONDOWN:
                if e.button in (BTN_A, BTN_START):
                    self.apply_choice()
                if e.button in (BTN_B, BTN_BACK):
                    self.leave(); return

    def apply_choice(self):
        name = self.options[self.idx]
        apply_theme(name)
        save_theme(name)
        self.saved = name
        push_screen(InfoDialog(t("settings_title"), [f"{t('theme')}: {t('theme_' + name)}"]))

    def draw(self):
        draw_background(screen)
        top = draw_screen_header(t("theme"), f"{t('current')}: {t('theme_' + self.saved)}")
        draw_footer(screen, f"A={t('hint_select')} | B={t('hint_return')} | Back={t('hint_back_settings')}")
        pitch, row_h = S(68), S(58)
        first, rows = list_window(len(self.options), self.idx, top, pitch)
        for i in range(first, min(len(self.options), first + rows)):
            name = self.options[i]
            rect = pygame.Rect(S(48), top + (i - first) * pitch, W - 2 * S(48), row_h)
            current = name == self.saved
            draw_list_row(rect, i == self.idx, t("theme_" + name), current=current)
            # A swatch of the theme's accent, left of the tick
            r = S(13)
            cx = rect.right - S(20) - r - (2 * S(12) + S(16) if current else 0)
            pygame.draw.circle(screen, THEMES[name], (cx, rect.centery), r)
            pygame.draw.circle(screen, MUTED, (cx, rect.centery), r, max(1, S(2)))


class ResolutionScreen(BaseScreen):
    def __init__(self):
        # Common resolution options (including CRT resolutions)
        self.options = [
            ("Native (Borderless)", 0, 0),
            ("640x480", 640, 480),
            ("800x600", 800, 600),
            ("1024x768", 1024, 768),
            ("1280x960", 1280, 960),
            ("1280x1024", 1280, 1024),
            ("1600x1200", 1600, 1200),
            ("800x480", 800, 480),
            ("1024x600", 1024, 600),
            ("1280x720", 1280, 720),
            ("1280x800", 1280, 800),
            ("1366x768", 1366, 768),
            ("1600x900", 1600, 900),
            ("1920x1080", 1920, 1080),
            ("2560x1440", 2560, 1440),
            ("3840x2160", 3840, 2160),
        ]
        self.idx = 0
        self.scroll_offset = 0
        # Find current resolution
        current_w, current_h = W, H
        for i, (label, w, h) in enumerate(self.options):
            if label == "Native (Borderless)" and not load_saved_resolution():
                self.idx = i
                break
            elif w == current_w and h == current_h:
                self.idx = i
                break

    def handle(self, events):
        # Process analog stick for navigation (arcade cabinet support)
        analog_v, _analog_h = process_analog_navigation(events)
        if analog_v == 1:  # Down
            self.idx = (self.idx + 1) % len(self.options)
        elif analog_v == -1:  # Up
            self.idx = (self.idx - 1) % len(self.options)

        for e in events:
            if e.type == pygame.QUIT:
                clean_exit(0)
            if e.type == pygame.KEYDOWN:
                if e.key in (pygame.K_ESCAPE,):
                    pop_screen(); return
                if e.key in (pygame.K_DOWN,):
                    self.idx = (self.idx + 1) % len(self.options)
                if e.key in (pygame.K_UP,):
                    self.idx = (self.idx - 1) % len(self.options)
                if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.apply_choice()
            if e.type == pygame.JOYHATMOTION:
                _x, y = e.value
                if y == -1:
                    self.idx = (self.idx + 1) % len(self.options)
                elif y == 1:
                    self.idx = (self.idx - 1) % len(self.options)
            if e.type == pygame.JOYBUTTONDOWN:
                if e.button in (BTN_A, BTN_START):
                    self.apply_choice()
                if e.button in (BTN_B, BTN_BACK):
                    pop_screen(); return

    def apply_choice(self):
        # Display is now fixed at 1280x720 with SCALED|FULLSCREEN to prevent KMS corruption
        # Resolution changes are disabled for safe operation on Batocera KMS/DRM backend
        msg = [
            "Resolution is fixed at 1280x720 for safe operation.",
            "The display uses pygame.SCALED to fit your screen",
            "without changing the video mode or corrupting KMS."
        ]
        push_screen(InfoDialog(t("settings_title"), msg))

    def draw(self):
        draw_background(screen)
        saved_res = load_saved_resolution()
        current_label = f"{saved_res[0]}x{saved_res[1]}" if saved_res else "Native (Borderless)"
        top = draw_screen_header(t("resolution"), f"{t('current')}: {current_label} ({W}x{H})")
        draw_footer(screen, f"A={t('hint_select')} | B={t('hint_return')} | Back={t('hint_close_settings')}")
        pitch, row_h = S(68), S(58)
        first, rows = list_window(len(self.options), self.idx, top, pitch)
        self.scroll_offset = first
        for i in range(first, min(len(self.options), first + rows)):
            label, res_w, res_h = self.options[i]
            if saved_res:
                current = (res_w, res_h) == tuple(saved_res[:2])
            else:
                current = not res_w
            rect = pygame.Rect(S(48), top + (i - first) * pitch, W - 2 * S(48), row_h)
            draw_list_row(rect, i == self.idx, label, current=current)


def push_screen(s: BaseScreen):
    SCREENS.append(s)

def pop_screen():
    if SCREENS:
        SCREENS.pop()


def main():
    push_screen(MenuScreen(t("main_title"), TOP_LEVEL))

    # Check for controller mapping before showing changelog
    if not _apply_saved_button_map_if_any():
        try:
            _auto = os.environ.get("BUA_AUTOMAP_ON_FIRST_RUN", "1").strip() in ("1","true","yes")
            if pygame.joystick.get_count() > 0 and _auto:
                run_manual_button_mapper()
        except Exception:
            pass

    # Show changelog if there's new content
    if should_show_changelog():
        push_screen(ChangelogDialog())

    while True:
        events = pygame.event.get()
        # Handle window resize for windowed mode
        # React to device add/remove and resizing
        global PAD_STYLE, JOYS, LAST_JOY_COUNT
        curr_count = pygame.joystick.get_count()
        if curr_count != LAST_JOY_COUNT:
            # Rebuild joystick handles
            JOYS = [pygame.joystick.Joystick(i) for i in range(curr_count)]
            for j in JOYS:
                try:
                    j.init()
                except Exception:
                    pass
            LAST_JOY_COUNT = curr_count
            PAD_STYLE = detect_pad_style()
            update_button_mapping()

        open_settings = False
        for ev in events:
            if ev.type == pygame.VIDEORESIZE and os.environ.get("BUA_WINDOWED"):
                handle_resize(ev.w, ev.h)
            # Pygame 2 joy hotplug events
            if ev.type in (getattr(pygame, 'JOYDEVICEADDED', None), getattr(pygame, 'JOYDEVICEREMOVED', None)):
                PAD_STYLE = detect_pad_style()
                update_button_mapping()
                # If a controller was just added and no mapping exists, prompt user to map it
                if ev.type == getattr(pygame, 'JOYDEVICEADDED', None):
                    if pygame.joystick.get_count() > 0 and not _load_saved_button_map():
                        # Check if auto-mapping is enabled (default yes)
                        _auto = os.environ.get("BUA_AUTOMAP_ON_FIRST_RUN", "1").strip() in ("1","true","yes")
                        if _auto:
                            try:
                                ok = run_manual_button_mapper()
                                if ok:
                                    msg = [t("controller_mapped") if hasattr(t, '__call__') else "Controller mapped successfully!"]
                                    push_screen(InfoDialog(t("settings_title") if hasattr(t, '__call__') else "Settings", msg))
                            except Exception:
                                pass
            # Global: Back opens Settings
            if ev.type == pygame.JOYBUTTONDOWN:
                try:
                    if ev.button == BTN_BACK:
                        open_settings = True
                except Exception:
                    pass
            # Keyboard AltGr (Right Alt) acts as Back -> open Settings
            if ev.type == pygame.KEYDOWN:
                try:
                    if ev.key == pygame.K_RALT:
                        open_settings = True
                except Exception:
                    pass
        # If requested, open Settings and consume the Back event for this frame
        if open_settings:
            try:
                top = SCREENS[-1] if SCREENS else None
                # Not over Settings itself, or over a running BUA uninstall
                if not isinstance(top, (SettingsScreen, ControllerLayoutScreen, ThemeScreen, BuaUninstallRunScreen)):
                    push_screen(SettingsScreen())
                # Filter out Back button events so Settings doesn't immediately close
                events = [e for e in events if not (
                    (getattr(e, 'type', None) == pygame.JOYBUTTONDOWN and getattr(e, 'button', None) == BTN_BACK)
                    or (getattr(e, 'type', None) == pygame.KEYDOWN and getattr(e, 'key', None) == pygame.K_RALT)
                )]
            except Exception:
                pass
        if not SCREENS:
            break
        curr = SCREENS[-1]
        curr.handle(events)
        curr.update()
        curr.draw()
        # Persistent hints overlay across all screens
        draw_persistent_hints(screen)
        pygame.display.flip()
        clock.tick(60)


def play_splash_and_load():
    """Play splash video while loading assets and translations in background."""
    import tempfile

    # Start background loading immediately
    loading_complete = threading.Event()

    def load_in_background():
        """Load the app list, translations and assets in background."""
        # The app list downloads alongside the translations and assets
        app_list_thread = threading.Thread(target=load_app_tables, daemon=True)
        app_list_thread.start()
        try:
            # Load translations
            load_language()
            # Load cards per page preference
            load_saved_cards_per_page()
            # Load the color theme (before the background is built)
            load_saved_theme()
            # Load assets (images, icons)
            init_assets()
        except Exception as e:
            print(f"[BUA] Error loading assets: {e}")
        finally:
            app_list_thread.join()
            loading_complete.set()

    print("[BUA] Loading assets in background...")
    loader_thread = threading.Thread(target=load_in_background, daemon=True)
    loader_thread.start()

    # Download and play splash video while loading
    splash_url = "https://raw.githubusercontent.com/batocera-unofficial-addons/batocera-unofficial-addons/main/app/extra/splash.mp4"
    splash_file = None

    try:
        # Check if cached splash exists
        if os.path.exists(SPLASH_CACHE_FILE):
            print("[BUA] Using cached splash video")
            splash_file = SPLASH_CACHE_FILE
        else:
            # Download splash with retry logic
            print("[BUA] Downloading splash video...")
            splash_data = fetch_url_with_retry(
                splash_url,
                headers={"User-Agent": "BUA-Splash"},
                timeout=5,
                retries=2
            )

            # Save to cache
            try:
                os.makedirs(os.path.dirname(SPLASH_CACHE_FILE), exist_ok=True)
                with open(SPLASH_CACHE_FILE, 'wb') as f:
                    f.write(splash_data)
                splash_file = SPLASH_CACHE_FILE
                print(f"[BUA] Splash video cached to {SPLASH_CACHE_FILE}")
            except Exception as e:
                # If caching fails, use temp file
                print(f"[BUA] Could not cache splash: {e}, using temp file")
                with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as f:
                    f.write(splash_data)
                    splash_file = f.name

        if splash_file:
            print(f"[BUA] Playing splash video...")

        # Play video in the pygame window using cv2
        try:
            import cv2

            video = cv2.VideoCapture(splash_file)
            fps = video.get(cv2.CAP_PROP_FPS) or 30
            frame_delay = 1.0 / fps

            global screen
            video_running = True
            last_frame_time = 0

            while video_running and not loading_complete.is_set():
                current_time = pygame.time.get_ticks() / 1000.0

                # Only read next frame if enough time has passed
                if current_time - last_frame_time >= frame_delay:
                    ret, frame = video.read()

                    if not ret:
                        # Loop video
                        video.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        continue

                    # Convert BGR to RGB
                    frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

                    # Scale frame to screen size
                    frame = cv2.resize(frame, (screen.get_width(), screen.get_height()))

                    # Transpose for pygame
                    frame = frame.swapaxes(0, 1)

                    # Convert to pygame surface and display
                    frame_surface = pygame.surfarray.make_surface(frame)

                    # Center the frame on screen
                    x = (screen.get_width() - frame_surface.get_width()) // 2
                    y = (screen.get_height() - frame_surface.get_height()) // 2

                    # Display frame centered
                    screen.fill((0, 0, 0))  # Clear screen with black
                    screen.blit(frame_surface, (x, y))
                    pygame.display.flip()

                    last_frame_time = current_time

                # Handle events to prevent freezing
                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        video_running = False

                pygame.time.Clock().tick(60)

            video.release()

        except (ImportError, Exception) as e:
            print(f"[BUA] Could not play video with cv2: {e}, showing loading screen instead")
            # Show a simple loading screen if ffplay not available (e.g., on Windows)
            # Use existing screen instead of creating new unsafe fullscreen mode
            splash_screen = screen
            splash_screen.fill((20, 24, 31))

            # Show loading text
            font = pygame.font.Font(None, 72)
            text = font.render("Loading...", True, (235, 242, 247))
            text_rect = text.get_rect(center=(splash_screen.get_width() // 2, splash_screen.get_height() // 2))
            splash_screen.blit(text, text_rect)
            pygame.display.flip()

            loading_complete.wait()

        # Clean up temp file only (not cached file)
        if splash_file and splash_file != SPLASH_CACHE_FILE:
            try:
                os.unlink(splash_file)
            except:
                pass

    except Exception as e:
        print(f"[BUA] Could not download/play splash video: {e}")
        print(f"[BUA] Showing loading screen fallback")
        # Show a simple loading screen as fallback
        try:
            splash_screen = screen
            splash_screen.fill((20, 24, 31))
            font = pygame.font.Font(None, 72)
            text = font.render("Loading...", True, (235, 242, 247))
            text_rect = text.get_rect(center=(splash_screen.get_width() // 2, splash_screen.get_height() // 2))
            splash_screen.blit(text, text_rect)
            pygame.display.flip()
        except:
            pass
        # Just wait for loading without video
        loading_complete.wait()

    # Wait for loading to complete if not already done
    loading_complete.wait()

    # Initialize TOP_LEVEL now that translations are loaded
    global TOP_LEVEL
    TOP_LEVEL = get_top_level()

    # Set window caption now that translations are loaded
    pygame.display.set_caption(t('main_title'))

    print("[BUA] Ready!")

def setup_window_rules():
    """Keep BUA's window rules for Batocera's Wayland desktop (labwc) current.

    labwc leaves add-on windows small and without a title bar unless it has a
    rule for them (Openbox on X11 made every window full screen). The
    bua_window_rules service applies app/window_rules.txt to labwc at every
    boot; this refreshes the list and the service on each launch and applies
    any change straight away. Runs in the background so it never slows the
    menu, and does nothing when Batocera has no labwc (X11/Openbox)."""
    if not os.path.exists("/usr/share/labwc/rc.xml"):
        return

    def worker():
        base = "https://raw.githubusercontent.com/batocera-unofficial-addons/batocera-unofficial-addons/main/app/"
        targets = [
            (base + "bua_window_rules", "/userdata/system/services/bua_window_rules", 0o755),
            (base + "window_rules.txt", "/userdata/system/add-ons/bua/window_rules.txt", 0o644),
        ]
        changed = False
        for url, path, mode in targets:
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "BUA-Installer"})
                with urllib.request.urlopen(req, timeout=10) as response:
                    data = response.read()
            except Exception as e:
                print(f"[BUA] Could not fetch {os.path.basename(path)}: {e}")
                continue
            try:
                with open(path, "rb") as f:
                    if f.read() == data:
                        continue
            except OSError:
                pass
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
            os.chmod(path, mode)
            changed = True
        service = "/userdata/system/services/bua_window_rules"
        if changed and os.path.exists(service):
            subprocess.run(["batocera-services", "enable", "bua_window_rules"],
                           check=False, timeout=10, capture_output=True)
            subprocess.run(["bash", service, "start"], check=False, timeout=60, capture_output=True)
            print("[BUA] Window rules updated")

    threading.Thread(target=worker, daemon=True).start()

def setup_custom_service_handler():
    """Download custom_service_handler when it is missing or older than v2,
    switch it on and let it link custom.sh to custom_service (see the
    handler's own comments)."""
    SERVICE_FILE = "/userdata/system/services/custom_service_handler"
    SERVICE_URL = "https://raw.githubusercontent.com/batocera-unofficial-addons/batocera-unofficial-addons/main/app/custom_service_handler"
    VERSION_TAG = "# BUA custom_service_handler v2"

    try:
        # Already the current handler
        if os.path.exists(SERVICE_FILE):
            try:
                with open(SERVICE_FILE, "r", encoding="utf-8", errors="replace") as f:
                    if VERSION_TAG in f.read():
                        return
            except OSError:
                pass

        print("[BUA] Downloading custom_service_handler...")

        # Ensure services directory exists
        os.makedirs("/userdata/system/services", exist_ok=True)

        # Download the service file
        req = urllib.request.Request(SERVICE_URL, headers={"User-Agent": "BUA-Installer"})
        with urllib.request.urlopen(req, timeout=10) as response:
            service_content = response.read()

        # Write service file
        with open(SERVICE_FILE, 'wb') as f:
            f.write(service_content)

        # Make it executable
        os.chmod(SERVICE_FILE, 0o755)

        print("[BUA] custom_service_handler downloaded successfully")

        # Enable it, then link custom.sh to custom_service now. "migrate"
        # runs no boot lines: they already ran at this boot.
        subprocess.run(["batocera-services", "enable", "custom_service_handler"],
                      check=False, timeout=10, capture_output=True)
        subprocess.run(["bash", SERVICE_FILE, "migrate"],
                      check=False, timeout=30, capture_output=True)

        print("[BUA] custom_service_handler enabled; custom.sh linked to custom_service")

    except Exception as e:
        print(f"[BUA] Could not setup custom_service_handler: {e}")

def ensure_usercustomize():
    """Install BUA's Python hook for add-on generators when it is missing, such
    as after a Batocera update that brings a new Python version."""
    usercustomize_path = f"/userdata/system/.local/lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages/usercustomize.py"
    if not os.path.exists(usercustomize_path):
        try:
            os.makedirs(os.path.dirname(usercustomize_path), exist_ok=True)
            subprocess.run(
                ["curl", "-fLs", "-o", usercustomize_path,
                 "https://raw.githubusercontent.com/batocera-unofficial-addons/batocera-unofficial-addons/main/app/usercustomize.py"],
                check=False
            )
        except Exception as e:
            print(f"[BUA] Failed to install usercustomize.py: {e}")

def live_update():
    ensure_usercustomize()
    symlink_manager_path = "/userdata/system/services/symlink_manager"
    update_tag = "# Updated 11/12/25"

    # If script exists and contains the update tag, nothing to do
    if os.path.exists(symlink_manager_path):
        try:
            with open(symlink_manager_path, "r", encoding="utf-8") as f:
                contents = f.read()
            if update_tag in contents:
                return
        except Exception as e:
            print(f"[BUA] Could not read symlink_manager for update check: {e}")

    # Live-update / reinstall BUA silently
    try:
        subprocess.run(
            ["bash", "-lc", "curl -L install.batoaddons.app | bash"],
            check=False
        )
    except Exception as e:
        print(f"[BUA] Failed to reinstall BUA from install.batoaddons.app: {e}")

def check_symlink_manager_and_warn():
    symlink_manager_path = "/userdata/system/services/symlink_manager"

    # If symlink_manager is present, nothing to do
    if os.path.exists(symlink_manager_path):
        return

    # Re-run the BUA installer (non-fatal if it fails)
    try:
        subprocess.run(
            ["bash", "-lc", "curl -L install.batoaddons.app | bash"],
            check=False
        )
    except Exception as e:
        print(f"[BUA] Failed to reinstall BUA from install.batoaddons.app: {e}")

    # Simple BUA-style modal message using pygame
    title = "Reinstallation Required"
    body_lines = [
        "You've run the RGS install script since installing BUA!",
        "",
        "BUA has reinstalled, but previous application installs",
        "will need to be installed again.",
        "",
    ]

    # Blocking loop until user acknowledges
    clock = pygame.time.Clock()
    acknowledged = False

    while not acknowledged:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                clean_exit(0)

            if event.type == pygame.KEYDOWN:
                if event.key in (
                    pygame.K_RETURN,
                    pygame.K_KP_ENTER,
                    pygame.K_SPACE,
                    pygame.K_ESCAPE,
                ):
                    acknowledged = True

            if event.type == pygame.JOYBUTTONDOWN:
                if event.button in (BTN_A, BTN_B, BTN_START):
                    acknowledged = True

        # Draw background + centered card
        draw_background(screen)

        cx, cy = W // 2, H // 2
        box_w = min(S(800), W - S(80))
        box_h = S(280)
        rect = pygame.Rect(cx - box_w // 2, cy - box_h // 2, box_w, box_h)

        pygame.draw.rect(screen, CARD, rect, border_radius=16)
        pygame.draw.rect(screen, SELECT, rect, width=3, border_radius=16)

        # Title
        draw_text(
            screen,
            title,
            FONT,
            FG,
            (rect.x + S(20), rect.y + S(20)),
        )

        # Body text
        y = rect.y + S(70)
        for line in body_lines:
            draw_text(
                screen,
                line,
                FONT_SMALL,
                FG if line else MUTED,
                (rect.x + S(20), y),
            )
            y += S(26)

        pygame.display.flip()
        clock.tick(60)

# ------------------------------
# Updater (runs from BUA's main branch)
# ------------------------------
# The version-aware Updater lives in app/updater/ in this repo and runs
# straight from main, the way this file does. At start BUA downloads the
# files app/updater/files.json lists into a temporary folder, deleted when
# BUA exits, and runs bua_updater_overlay.py from it. Nothing is installed
# or kept on the box: boxes run exactly what was reviewed on main.
UPDATER_BASE_URL = f"{BUA_BASE_URL}/app/updater"
UPDATER_DIR = ""          # this run's temporary folder, once loaded
UPDATER_LOADED = False
UPDATER_LOAD_ERROR = ""   # why the Updater couldn't be loaded, if it couldn't
_UPDATER_PATH = re.compile(r"[A-Za-z0-9_+.-]+(?:/[A-Za-z0-9_+.-]+)*")
_UPDATER_MAX_BYTES = 4 * 1024 * 1024


def _check_updater_path(relative: str):
    if not _UPDATER_PATH.fullmatch(relative) or ".." in relative.split("/"):
        raise ValueError(f"unsafe updater path: {relative}")


# Waits before the second and third try of an Updater download. GitHub often
# resets one connection out of many on Wi-Fi, and the Updater makes about 15
# at each start: without retrying, one reset meant no Updater.
UPDATER_RETRY_WAITS = (1, 2)


def updater_read_url(url: str, max_bytes: int, timeout: float = 10) -> bytes:
    """GET url, at most max_bytes, tried up to 3 times. On some home networks
    GitHub drops many IPv6 connections, so the last try uses IPv4 (as
    download_with_retries does). A 4xx answer or a file that is too large is
    not tried again: those don't fix themselves."""
    name = url.rsplit("/", 1)[-1]
    waits = (0,) + UPDATER_RETRY_WAITS
    for attempt, wait in enumerate(waits, 1):
        if wait:
            time.sleep(wait)
        try:
            request = urllib.request.Request(
                url, headers={"User-Agent": "BUA-Updater", "Cache-Control": "no-cache"})
            open_url = _open_ipv4 if attempt == len(waits) else urllib.request.urlopen
            with open_url(request, timeout=timeout) as response:
                data = response.read(max_bytes + 1)
        except Exception as exc:
            permanent = isinstance(exc, urllib.error.HTTPError) and exc.code < 500
            if permanent or attempt == len(waits):
                raise
            print(f"[BUA] {name}: {exc}; trying again")
            continue
        if len(data) > max_bytes:
            raise ValueError(f"{name} is too large")
        return data
    raise AssertionError("unreachable")


def _updater_fetch(relative: str, timeout: float = 10) -> bytes:
    """One file of app/updater/ from main."""
    _check_updater_path(relative)
    return updater_read_url(f"{UPDATER_BASE_URL}/{relative}", _UPDATER_MAX_BYTES, timeout)


def _updater_write(base: str, relative: str, data: bytes) -> str:
    path = os.path.join(base, *relative.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "wb") as fh:
        fh.write(data)
    os.replace(path + ".part", path)
    return path


def updater_fetch_file(relative: str) -> str:
    """Download one file of app/updater/ into this run's folder, unless it's
    already there, and return its path."""
    _check_updater_path(relative)
    if not UPDATER_DIR:
        raise RuntimeError("the Updater isn't loaded")
    path = os.path.join(UPDATER_DIR, *relative.split("/"))
    if os.path.isfile(path):
        return path
    return _updater_write(UPDATER_DIR, relative, _updater_fetch(relative))


def _remove_updater_dir():
    if UPDATER_DIR:
        shutil.rmtree(UPDATER_DIR, ignore_errors=True)


atexit.register(_remove_updater_dir)

# Standard library functions the updater package must not replace. It runs
# inside BUA, so a replacement would change every download and command BUA
# makes, not just the updater's (a GitHub answer cache once hid a newly
# added logo for hours). Their originals are saved here, before the package
# loads, and put back after it loads and after each of its hooks runs.
PROTECTED_STDLIB = (
    (urllib.request, ("urlopen", "urlretrieve", "build_opener", "install_opener", "OpenerDirector")),
    (subprocess, ("run", "Popen", "call", "check_call", "check_output")),
    (os, ("system", "popen")),
)
_STDLIB_ORIGINALS = {(module, attr): getattr(module, attr)
                     for module, attrs in PROTECTED_STDLIB for attr in attrs
                     if hasattr(module, attr)}


def restore_stdlib(context: str):
    """Put back any protected function the updater package replaced."""
    for (module, attr), original in _STDLIB_ORIGINALS.items():
        if getattr(module, attr, None) is not original:
            setattr(module, attr, original)
            print(f"[BUA] Updater package replaced {module.__name__}.{attr} ({context}); put back")


BUA_HOOKS = {"wrap_install": [], "job_finished": [], "startup": []}


def run_hooks(event: str, *args):
    for hook in BUA_HOOKS.get(event, []):
        try:
            hook(*args)
        except Exception as exc:
            print(f"[BUA] {event} hook failed: {exc}")
        finally:
            restore_stdlib(f"{event} hook")


def run_wrap_install_hooks(name: str, cmd: str):
    """Returns (cmd, extra shell setup) after the wrap_install hooks."""
    extra = ""
    for hook in BUA_HOOKS.get("wrap_install", []):
        try:
            cmd, setup = hook(name, cmd)
            extra += setup or ""
        except Exception as exc:
            print(f"[BUA] wrap_install hook failed: {exc}")
        finally:
            restore_stdlib("wrap_install hook")
    return cmd, extra


# What the installed updater package (updater-v1 to v4) left on boxes.
# Nothing uses it once the Updater runs from main.
OLD_UPDATER_LEFTOVERS = (
    "/userdata/system/add-ons/bua/updater",
    "/userdata/system/add-ons/bua/updater.previous",
    "/userdata/system/add-ons/bua/.updater-cache/github-api",
    "/userdata/system/add-ons/bua/.updater-cache/update-catalog.json",
    # The hashes of the previous Switch pack, which the Updater checked
    "/userdata/system/add-ons/bua/.updater-cache/switch-component-assets.json",
    "/userdata/system/add-ons/bua/.bua-updater-failed",
)


def _remove_old_updater_package():
    for path in OLD_UPDATER_LEFTOVERS:
        try:
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path)
            elif os.path.lexists(path):
                os.remove(path)
            else:
                continue
            print(f"[BUA] Removed the old updater package's {path}")
        except OSError as exc:
            print(f"[BUA] Could not remove {path}: {exc}")


def _download_updater_files() -> Dict[str, bytes]:
    """Every file app/updater/files.json lists. Downloaded side by side: one
    after another they took 7-10 s, and BUA's start waited for them."""
    from concurrent.futures import ThreadPoolExecutor
    listing = json.loads(_updater_fetch("files.json").decode("utf-8"))
    files = listing.get("files") if isinstance(listing, dict) else None
    if not isinstance(files, list) or "bua_updater_overlay.py" not in files:
        raise ValueError("app/updater/files.json lists no updater")
    names = [str(relative) for relative in files]
    with ThreadPoolExecutor(max_workers=min(8, len(names))) as pool:
        return dict(zip(names, pool.map(_updater_fetch, names)))


UPDATER_PREFETCH = None  # the download started before the splash, if any


def prefetch_updater_package():
    """Start downloading the Updater while the splash plays, so the screen
    doesn't stay black meanwhile. load_updater_package waits for it."""
    global UPDATER_PREFETCH
    from concurrent.futures import ThreadPoolExecutor
    pool = ThreadPoolExecutor(max_workers=1)
    UPDATER_PREFETCH = pool.submit(_download_updater_files)
    pool.shutdown(wait=False)


def load_updater_package() -> bool:
    """Download the Updater from main (app/updater/files.json) and load it.
    If that fails, everything it changed is put back and UPDATER_LOAD_ERROR
    says why; the Updater menu then tries again. Standard library functions
    it replaces (PROTECTED_STDLIB) are put back either way."""
    global UPDATER_DIR, UPDATER_LOADED, UPDATER_LOAD_ERROR, UPDATER_PREFETCH
    if UPDATER_LOADED:
        return True
    import tempfile
    prefetch, UPDATER_PREFETCH = UPDATER_PREFETCH, None  # a retry downloads again
    saved = dict(globals())
    saved_hooks = {k: list(v) for k, v in BUA_HOOKS.items()}
    work = tempfile.mkdtemp(prefix="bua-updater-")
    try:
        # Loaded here, before BUA's menu starts, so its hooks are in place for
        # every install
        for relative, data in (prefetch.result() if prefetch else _download_updater_files()).items():
            _updater_write(work, relative, data)
        with open(os.path.join(work, "bua_updater_overlay.py"), encoding="utf-8") as fh:
            code = compile(fh.read(), f"{UPDATER_BASE_URL}/bua_updater_overlay.py", "exec")
        UPDATER_DIR = work
        exec(code, globals())
    except Exception as exc:
        print(f"[BUA] Updater not loaded: {exc}")
        globals().clear()
        globals().update(saved)
        BUA_HOOKS.clear()
        BUA_HOOKS.update(saved_hooks)
        restore_stdlib("failed load")
        shutil.rmtree(work, ignore_errors=True)
        UPDATER_DIR = ""
        UPDATER_LOAD_ERROR = str(exc) or exc.__class__.__name__
        return False
    UPDATER_LOADED = True
    UPDATER_LOAD_ERROR = ""
    _remove_old_updater_package()
    restore_stdlib("load")
    run_hooks("startup")
    return True


if __name__ == "__main__":
    try:
        # Run live update block before anything else
        live_update_block()
        prefetch_updater_package()

        play_splash_and_load()
        load_updater_package()
        main()
    except KeyboardInterrupt:
        pass
    finally:
        # Check if killall emulationstation was deferred during installation
        # If so, run it now instead of just refreshing
        try:
            import subprocess
            import os

            if os.path.exists("/tmp/bua_killall_es_deferred"):
                print("[BUA] Running deferred killall for EmulationStation...")
                subprocess.run(["killall", "-9", "emulationstation"],
                             check=False, timeout=10, capture_output=True)
                # Clean up the flag file
                try:
                    os.remove("/tmp/bua_killall_es_deferred")
                except:
                    pass
            else:
                # Just refresh EmulationStation gamelist
                print("[BUA] Refreshing EmulationStation gamelists...")
                subprocess.run(["curl", "http://127.0.0.1:1234/reloadgames"],
                             check=False, timeout=10, capture_output=True)
        except Exception as e:
            print(f"[BUA] Could not refresh ES: {e}")


