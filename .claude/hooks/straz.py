#!/usr/bin/env python3
"""Strażnik zespołu agentów (hook PreToolUse Claude Code i GitHub Copilot CLI).

Copilot czyta ten sam hook z .claude/settings.json, ale jego narzędzia mają inne nazwy
i pola (powershell/command, view/path, apply_patch z tekstem łatki). Te same reguły
stosujemy do obu: polecenia powłoki i ścieżki plików są wyciągane z obu formatów.

Dostaje na stdin JSON z nazwą narzędzia i jego argumentami. Odpowiada:
- deny  - polecenie niszczące albo wyciek sekretów; agent musi zapytać Dariusza,
- ask   - krok wymagający zgody Dariusza (Claude Code pyta człowieka): zmiany w HA, push,
          scalenie PR, aktualizacja dodatku, zmiana hooków, ustawień i ról agentów,
- nic   - zwykła praca, przepuszczamy.

Zielona bramka to plik <git-common-dir>/brama.json zapisany przez agenta
`straznik-weryfikacji` (`python3 .claude/hooks/straz.py zapisz-brame <sha>`) po tym, jak
przeszły wszystkie kontrole z CI i recenzja nie ma uwag blokujących. Plik leży w
katalogu .git, więc widzą go wszystkie worktree i nie trafia do repozytorium. Bramka
to warunek, nie zgoda: scalenie i aktualizacja dodatku zawsze pytają Dariusza.
"""

import json
import os
import posixpath
import re
import subprocess
import sys
import time
import urllib.parse

# Ile godzin zielona bramka jest ważna
BRAMA_WAZNA_H = 3

# `git push` jako podpolecenie, także z przełącznikami gita przed nim
# (git -C <ścieżka> -c "<opcja>" --no-pager push). Słowo „push” w opisie commita
# (git commit -m "push ...") to argument innego podpolecenia, więc się nie liczy.
_ARG = r"""("[^"]*"|'[^']*'|\S+)"""
# Początek polecenia git aż do podpolecenia (także git.exe i "git" w cudzysłowie)
_GIT = r"\bgit(\.exe)?[\"']?(\s+(-[Cc]\s+" + _ARG + r"|--?[\w-]+(=" + _ARG + r")?))*\s+[\"']?"
GIT_PUSH = _GIT + r"push\b"

# Polecenia, których agent nigdy nie uruchamia sam
ZAKAZANE_BASH = [
    (r"\brm\s+(-\S+\s+)*-[a-zA-Z]*r", "rm -r usuwa całe katalogi bez kosza"),
    (
        GIT_PUSH + r"[^|;&\n]*(--force\b|--force-with-lease\b|\s-f\b|\s\+\S)",
        "force push nadpisuje historię",
    ),
    (
        GIT_PUSH + r"[^|;&\n]*\b(origin\s+)?(HEAD:)?(refs/heads/)?main\b",
        "push prosto na main - zmiany idą przez PR",
    ),
    (r"\bgit\s+reset\s+--hard\b", "reset --hard kasuje niezapisaną pracę"),
    (r"\bgit\s+clean\s+-[a-zA-Z]*f", "git clean -f usuwa pliki"),
    (r"\bgit\s+branch\s+-D\b", "usuwanie gałęzi bez sprawdzenia scalenia"),
    (r"\bgit\s+worktree\s+remove\b.*--force", "usuwanie worktree z niezapisaną pracą"),
    (r"\b(drop|truncate)\s+table\b", "kasowanie tabeli w bazie"),
    (r"\bsqlite3\b.*\b(delete|update|drop|alter)\b", "zmiana danych w bazie z palca"),
    (r"\bsqlite3\b.*\bdata/", "bezpośrednia zmiana prawdziwej bazy"),
    (r"\b(printenv|env)\s*($|\|)", "wypisywanie zmiennych środowiska (sekrety)"),
    (
        r"\b(cat|less|head|tail)\b[^|;&]*\.env\b(?!\.example)",
        "czytanie pliku .env (sekrety)",
    ),
    (r"--no-verify\b", "pomijanie kontroli gita"),
    # Te same zakazy w składni PowerShell (powłoka Copilota na Windows)
    (
        r"\b(Remove-Item|ri|rd|rmdir|del|erase)\b.*\s-r(e(c(u(r(s(e)?)?)?)?)?)?\b",
        "rm -r usuwa całe katalogi bez kosza",
    ),
    (
        r"\b(Get-ChildItem|gci|dir|ls|Get-Item|gi|Get-Content|gc)\b[^|;&]*\benv:",
        "wypisywanie zmiennych środowiska (sekrety)",
    ),
    (
        r"\b(Get-Content|Select-String)\b[^|;&]*\.env\b(?!\.example)",
        "czytanie pliku .env (sekrety)",
    ),
    # Krótkie aliasy (gc, type, more, sls) to też zwykłe słowa - liczą się tylko jako
    # polecenie: na początku linii albo po ; & | (
    (
        r"(?m)(^\s*|[;&|(]\s*)(gc|type|more|sls)\s[^|;&\n]*\.env\b(?!\.example)",
        "czytanie pliku .env (sekrety)",
    ),
]

# Ścieżki z zasadami agentów w poleceniu powłoki (odpowiednik PLIK_CHRONIONY niżej)
_SCIEZKA_ZASAD = (
    r"\.claude([/\\]+(hooks|agents|skills|commands|settings)|[/\\]*(?=[\"'\s]|$))"
    r"|\b(CLAUDE|CLAUDE\.local|GEMINI|AGENTS)\.md\b|copilot-instructions\.md\b|\.mcp\.json\b"
    r"|\.gitconfig\b|\.git[/\\]+(config|hooks|worktrees[/\\]+[^/\\\s]+[/\\]+config)\b"
)

# Polecenia, które zawsze wymagają zgody Dariusza (Claude Code pyta człowieka)
PYTAJ_BASH = [
    (GIT_PUSH, "push wysyła zmiany do GitHuba"),
    (r"\bgh\b[^|;&\n]*\spr\s+merge\b", "scalenie PR"),
    # Wywołanie API może mieć zapytanie GraphQL w kilku liniach, więc tu nowa linia nie kończy
    (r"\bgh\b[^|;&]*\sapi\b[^|;&]*(/merges?\b|mergePullRequest|AutoMerge)", "scalenie PR przez API"),
    # Zapis do hooków, ustawień i ról agentów (albo całego .claude): polecenie zapisujące
    # przed ścieżką. Wzorce tekstowe chronią przed pomyłką, nie przed celowym obejściem.
    # Krótkie aliasy PowerShell i cmd (mi, ni, sc, copy...) to też zwykłe słowa, więc liczą
    # się tylko jako polecenie: na początku linii albo po ; & | (
    (
        r"(?m)(>|\btee\b|\bcp\b|\bmv\b|\bln\b|\brm\b|\bsed\b[^|;&\n]*\s-i|\bperl\b[^|;&\n]*\s-i|"
        r"\bSet-Content\b|\bAdd-Content\b|\bOut-File\b|\bCopy-Item\b|\bMove-Item\b|"
        r"\bRename-Item\b|\bNew-Item\b|\bRemove-Item\b|\bpatch\b|\btar\b|\bunzip\b|"
        r"(^\s*|[;&|(]\s*)(del|copy|cpi|move|mi|ren|rni|ni|sc|ac)\s|"
        r"\bgit\b[^|;&\n]*\s(checkout|restore|apply|mv|rm)\b)"
        r"[^|;&\n]*(" + _SCIEZKA_ZASAD + r")",
        "zmiana zasad agentów (hooki, ustawienia, role, skille, instrukcje, konfiguracja gita)",
    ),
    # git config zapisuje .git/config (np. alias albo core.hooksPath); odczyt przepuszczamy
    (
        _GIT + r"config[\"']?(\s+--(local|global|system|worktree|show-origin|show-scope|null|name-only)\b)*+"
        r"(?!\s+(--get\b|--get-all\b|--get-regexp\b|--list\b|-l\b|get\b|list\b))",
        "git config zmienia konfigurację repozytorium",
    ),
]

# Narzędzia powłoki: Claude Code (Bash, PowerShell) i Copilot (powershell/bash; write_*
# wpisuje tekst do już otwartej powłoki, więc to też polecenie). Nazwy porównujemy bez
# wielkości liter: narzędzie Claude Code to „PowerShell”, a Copilota „powershell”.
POWLOKI = {"bash", "powershell", "write_powershell", "write_bash"}
# Uprawnienia Copilota w cudzysłowie, np. "--deny-tool=shell(git push)" (CLAUDE.md, przegląd
# Copilota). To tekst argumentu, nie polecenie, więc nie może wywołać reguł o pushu. Tylko
# osobny argument w cudzysłowie (przed nim spacja albo początek, po nim spacja albo koniec),
# bez $ ani backticka: inaczej PowerShell mógłby wykonać nawias jako polecenie
# (np. "a"--deny-tool=shell(...)" "). Zakazy (deny) dowolne, zgoda (allow) tylko na git:*.
UPRAWNIENIE_COPILOTA = re.compile(
    r"""(?:^|(?<=\s))(["'])--(deny-tool=shell\([^()$`"'\n]*\)|allow-tool=shell\(git:\*\))\1(?=\s|$)"""
)
# Narzędzia plikowe: Claude Code (Read/Edit/Write) i Copilot (view/edit/create,
# apply_patch, wyszukiwanie rg/grep/glob)
PLIKOWE = {"Read", "Edit", "Write", "view", "edit", "create", "apply_patch", "rg", "grep", "glob"}
# Narzędzia plikowe, które zapisują
ZAPISUJACE = {"Edit", "Write", "edit", "create", "apply_patch"}
# .env, także jako maska wyszukiwania (.env*, *.env), ale nie .env.example
PLIK_ENV = re.compile(r"(^|/)[*?]*\.env[*?]*$")
# Zasady agentów: hooki, ustawienia, role, skille, CLAUDE.md, GEMINI.md oraz konfiguracja
# i hooki gita (alias albo core.hooksPath mogą obejść strażnika). Zmiana tylko po zgodzie
# Dariusza. Także w worktree, bo agent w worktree uruchamia hook z własnej kopii repo.
PLIK_CHRONIONY = re.compile(
    r"(^|/)(\.claude/+(hooks/|agents/|skills/|commands/|settings[^/]*\.json$)"
    r"|(CLAUDE|CLAUDE\.local|GEMINI|AGENTS)\.md$|\.github/+copilot-instructions\.md$|\.mcp\.json$"
    r"|\.gitconfig$|\.git$|\.git/+(config(\.worktree)?$|hooks/|worktrees/[^/]+/config(\.worktree)?$))",
    re.IGNORECASE,
)
# Krótka nazwa Windows 8.3 (np. CLAUDE~1) może ukryć chroniony katalog - też pytamy
NAZWA_8_3 = re.compile(r"(^|/)[^/]*~\d")
CHRONIONY_POWOD = "Zmiana zasad agentów (hooki, ustawienia, role, skille, instrukcje, konfiguracja gita) wymaga zgody Dariusza."
LATKA_PLIK = re.compile(r"^\*\*\* (?:Add File|Update File|Delete File|Move to): *(.+?)\s*$", re.M)

# Narzędzia Home Assistant (Claude Code: mcp__serwer__ha_x, Copilot: serwer-ha_x).
# Bez pytania przechodzą tylko narzędzia do odczytu; każde inne (wywołanie usługi,
# zmiana konfiguracji, sterowanie urządzeniami, restart, usuwanie) wymaga zgody Dariusza.
HA_NARZEDZIE = re.compile(r"(__|-)ha_\w+$", re.IGNORECASE)
# Serwer HA rozpoznajemy też po nazwie serwera, bo nie każdy nazywa narzędzia ha_*
# (np. wbudowany serwer MCP Home Assistant ma HassTurnOn, HassTurnOff...).
# Claude Code: mcp__<serwer>__<narzędzie>, Copilot: <serwer>-<narzędzie>.
_HA_NAZWA = r"(home[_-]?assistant|(?<![a-z])hass(?![a-z]))"
HA_SERWER = re.compile(
    # Claude Code: tylko człon serwera, bez przechodzenia przez __ do nazwy narzędzia
    r"^mcp__((?!__)[\w-])*?" + _HA_NAZWA + r"((?!__)[\w-])*?__"
    # Copilot: serwer-narzędzie (granicy nie da się ustalić jednoznacznie, pytamy szerzej)
    r"|^(?!mcp__)[\w-]*?" + _HA_NAZWA + r"[\w-]*?-",
    re.IGNORECASE,
)
# Intencje wbudowanego serwera MCP Home Assistant (HassTurnOn, HassLightSet...) niezależnie
# od nazwy serwera; wielkość liter ma znaczenie
HA_INTENCJA = re.compile(r"(__|-)Hass[A-Z]\w*$")
# Narzędzia do odczytu wbudowanego serwera MCP Home Assistant (dokładna nazwa)
HA_ODCZYT_WBUDOWANY = re.compile(r"(__|-)(GetLiveContext|GetDateTime)$")
# Zamknięta lista odczytu: nowe narzędzie serwera ha-mcp najpierw zapyta, dopóki go tu nie
# dopiszemy. Obraz z kamery celowo poza listą (dane domu).
HA_ODCZYT = re.compile(
    r"(__|-)ha_(get_(skill_guide|logs|state|entity|todo|integration|history|system_health"
    r"|overview|device|zone|operation_status|automation_traces|hacs_info)"
    r"|search|list_services|list_floors_areas|eval_template"
    r"|config_get_(calendar_events|automation|category|dashboard|label|scene|script)"
    r"|config_list_(dashboard_resources|groups|helpers))$",
    re.IGNORECASE,
)
# Scalenie PR i aktualizacja dodatku: zawsze pytamy, bramka tylko uzupełnia opis
WYMAGA_BRAMY = re.compile(
    r"((__|-)merge_pull_request|(__|-)ha_manage_app|(__|-)ha_manage_updates)$",
    re.IGNORECASE,
)


def katalog_git():
    """Wspólny katalog .git (ten sam dla repo i wszystkich worktree)."""
    cwd = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        return out
    except (OSError, subprocess.CalledProcessError):
        return None


def brama_zielona():
    d = katalog_git()
    if not d:
        return False, "nie znaleziono repozytorium"
    try:
        with open(os.path.join(d, "brama.json"), encoding="utf-8") as f:
            b = json.load(f)
    except (OSError, ValueError):
        return (
            False,
            "brak zielonej bramki (agent straznik-weryfikacji jej nie zapisał)",
        )
    if b.get("wynik") != "PASS":
        return False, "ostatnia bramka nie przeszła"
    if time.time() - b.get("czas", 0) > BRAMA_WAZNA_H * 3600:
        return False, f"zielona bramka starsza niż {BRAMA_WAZNA_H} h"
    return True, f"bramka PASS dla {b.get('sha', '?')[:8]}"


def odpowiedz(decyzja, powod):
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": decyzja,
                    "permissionDecisionReason": powod,
                }
            },
            ensure_ascii=False,
        )
    )


def sciezki(narzedzie, wejscie):
    """Wszystkie ścieżki plików z argumentów narzędzia (Claude Code i Copilot)."""
    if isinstance(wejscie, str):  # apply_patch Copilota dostaje sam tekst łatki
        return LATKA_PLIK.findall(wejscie)
    wynik = []
    # W rg/grep `pattern` to szukany tekst, nie ścieżka - liczy się tylko w glob
    klucze = ("file_path", "path", "glob") + (("pattern",) if narzedzie == "glob" else ())
    for klucz in klucze:
        if isinstance(wejscie.get(klucz), str):
            wynik.append(wejscie[klucz])
    for klucz in ("paths", "file_paths"):
        if isinstance(wejscie.get(klucz), list):
            wynik += [s for s in wejscie[klucz] if isinstance(s, str)]
    for klucz in ("input", "patch"):
        if isinstance(wejscie.get(klucz), str):
            wynik += LATKA_PLIK.findall(wejscie[klucz])
    return wynik


def normuj(sciezka):
    """Ścieżka w jednej postaci: / zamiast \\, bez ./ i ../, bez końcowych kropek i spacji
    w członach (Windows je obcina) i bez strumienia NTFS (plik::$DATA)."""
    s = sciezka.replace("\\", "/").strip()
    czlony = [c.rstrip(". ") or c for c in s.split("/")]
    s = posixpath.normpath("/".join(czlony)) if s else s
    return re.sub(r"(?<=[^/:]):[^/]*$", "", s)


# --- Klucze i hasła w treści -----------------------------------------------------------
# Opcje dodatków HA (np. Przepisy) zawierają klucze API i hasło aplikacji jawnym tekstem.
# Dariusz nie chce ich zmieniać, więc pilnujemy, żeby żaden agent ich nigdzie nie wysłał:
# w poleceniu, w zapisanym pliku, w komentarzu na GitHubie, w artefakcie, w wiadomości.
# - klucz o znanym formacie dostawcy: blokada,
# - wartość przy nazwie typu password / api_key / token / secret (długa, z cyframi i
#   literami): pytanie, bo podobnie wyglądają dane testowe.
# Nie łapiemy klucza rozbitego na części ani zakodowanego base64 - to ograniczenie.
# Uwaga: w tym pliku i w testach nie może być niczego, co pasuje do tych wzorców, bo hook
# zablokowałby własną edycję (stąd rozbite napisy niżej i klucze składane w testach).
KLUCZ_API = re.compile(
    r"(AIza[0-9A-Za-z_-]{30,}"  # Google API
    r"|AQ\.[0-9A-Za-z_-]{30,}"  # Google (Gemini), nowy format
    r"|gsk_[0-9A-Za-z]{30,}"  # Groq
    r"|mstrl_[0-9A-Za-z_-]{20,}"  # Mistral
    r"|sk-ant-[0-9A-Za-z_-]{20,}"  # Anthropic
    r"|sk-(proj|svcacct|admin)-[0-9A-Za-z_-]{20,}|(?<![\w-])sk-[0-9A-Za-z]{40,}"  # OpenAI
    r"|xai-[0-9A-Za-z]{30,}"  # xAI
    r"|gh[pousr]_[0-9A-Za-z]{30,}|github_pat_[0-9A-Za-z_]{30,}"  # GitHub
    r"|tskey-[a-z]+-[0-9A-Za-z-]{10,}"  # Tailscale
    r"|AKIA[0-9A-Z]{16}"  # AWS
    r"|-----BEGIN [A-Z ]*PRIV" r"ATE KEY-----"  # klucz prywatny PEM
    r"|eyJ[0-9A-Za-z_-]{10,}\.eyJ[0-9A-Za-z_-]{10,}\.[0-9A-Za-z_-]{10,}"  # JWT (token HA)
    r")"
)
# nazwa opcji z sekretem, potem : albo =, potem wartość bez kropek i nawiasów (to kod),
# co najmniej 8 znaków, z cyfrą i literą, i nie nazwa zmiennej typu APP_PASSWORD
SEKRET_PO_NAZWIE = re.compile(
    r"(?i:(pass" r"word|passwd|api_?key|secret|token|auth_?key|haslo|hasło)[\w-]*)"
    r"[\"']?[ \t]*[:=][ \t]*[\"']?"
    r"(?!(?-i:[A-Z][A-Z0-9]*_[A-Z0-9_]*)(?![^\s\"',;})\]]))"
    r"(?=[^\s\"',;})\]]*\d)(?=[^\s\"',;})\]]*[A-Za-z])"
    r"[^\s\"',;})\].(\[]{8,}(?![.(\[])"
)
# Pola, które niczego nie wysyłają: stary tekst w Edit (żeby dało się usunąć wyciek)
POLA_BEZ_WYSYLKI = {"old_string"}


def _dekoduj(t):
    """Tekst po zdjęciu kodowania URL (także wielokrotnego) i ucieczek \\" oraz \\'."""
    for _ in range(4):
        n = urllib.parse.unquote_plus(t).replace('\\"', '"').replace("\\'", "'")
        if n == t:
            break
        t = n
    return t


def napisy(wejscie):
    """Wszystkie napisy z argumentów narzędzia (także zagnieżdżone, z kluczami słowników
    i ich parami klucz: wartość), w postaci oryginalnej i zdekodowanej."""
    wynik = []
    stos = [wejscie]
    while stos:
        x = stos.pop()
        if isinstance(x, str):
            wynik += [x, _dekoduj(x)]
        elif isinstance(x, dict):
            x = {k: v for k, v in x.items() if k not in POLA_BEZ_WYSYLKI}
            # para klucz: wartość, np. opcja dodatku przekazana jako słownik
            wynik += [f'"{k}": "{v}"' for k, v in x.items() if isinstance(v, str) and len(v) < 2000]
            stos += [str(k) for k in x] + list(x.values())
        elif isinstance(x, (list, tuple)):
            stos += list(x)
    return wynik


def wysyla_sekret(wejscie):
    """(decyzja, rodzaj) albo None."""
    teksty = napisy(wejscie)
    for t in teksty:
        if KLUCZ_API.search(t):
            return "deny", "klucz API albo token"
    for t in teksty:
        if SEKRET_PO_NAZWIE.search(t):
            return "ask", "coś, co wygląda na hasło albo klucz przy nazwie opcji"
    return None


def sprawdz(dane):
    """Zwraca (decyzja, powód) albo None, gdy przepuszczamy."""
    narzedzie = dane.get("tool_name") or dane.get("toolName") or ""
    wejscie = dane.get("tool_input") or dane.get("toolArgs") or {}
    if isinstance(wejscie, str) and wejscie.lstrip().startswith("{"):
        try:  # argumenty jako tekst JSON zamiast obiektu
            wejscie = json.loads(wejscie)
        except ValueError:
            pass

    # Każde narzędzie (matcher w settings.json to ".*"): klucz albo hasło w argumentach
    sekret = wysyla_sekret(wejscie)
    if sekret and sekret[0] == "deny":
        return (
            "deny",
            f"Zablokowane: argumenty zawierają {sekret[1]} (np. z opcji dodatku HA). Nie "
            "wysyłamy i nie zapisujemy go nigdzie, także w skrócie. Opisz problem bez wartości.",
        )
    if sekret:
        return (
            "ask",
            f"Argumenty zawierają {sekret[1]}. Wymaga zgody Dariusza: hasła i klucze z opcji "
            "dodatków HA nie mogą nigdzie wyjść.",
        )

    if narzedzie.lower() in POWLOKI:
        polecenie = ""
        if isinstance(wejscie, dict):
            polecenie = str(wejscie.get("command") or wejscie.get("input") or "")
        polecenie = UPRAWNIENIE_COPILOTA.sub(" ", polecenie)
        for wzor, powod in ZAKAZANE_BASH:
            if re.search(wzor, polecenie, re.IGNORECASE):
                return (
                    "deny",
                    f"Zablokowane: {powod}. Zapytaj Dariusza albo zrób to inaczej.",
                )
        for wzor, powod in PYTAJ_BASH:
            if re.search(wzor, polecenie, re.IGNORECASE):
                return "ask", f"Wymaga zgody Dariusza: {powod}."
        return None

    if narzedzie in PLIKOWE:
        lista = [normuj(s) for s in sciezki(narzedzie, wejscie)]
        for sciezka in lista:
            if PLIK_ENV.search(sciezka):
                return "deny", "Plik .env zawiera sekrety - nie czytamy go i nie zmieniamy."
        if narzedzie in ZAPISUJACE:
            for sciezka in lista:
                if PLIK_CHRONIONY.search(sciezka) or NAZWA_8_3.search(sciezka):
                    return "ask", CHRONIONY_POWOD
        return None

    if WYMAGA_BRAMY.search(narzedzie):
        ok, powod = brama_zielona()
        if ok:
            return "ask", f"Scalenie/aktualizacja wymaga zgody Dariusza ({powod})."
        return "ask", f"Scalenie/aktualizacja wymaga zgody Dariusza, brak zielonej bramki: {powod}."

    serwer_ha = HA_SERWER.search(narzedzie)
    jest_ha = HA_NARZEDZIE.search(narzedzie) or serwer_ha or HA_INTENCJA.search(narzedzie)
    # Odczyt wbudowanego serwera liczy się tylko na serwerze HA, nie dla narzędzi ha_*
    odczyt = HA_ODCZYT.search(narzedzie) or (serwer_ha and HA_ODCZYT_WBUDOWANY.search(narzedzie))
    if jest_ha and re.search(r"(__|-)ha_(get|list)_(app|addon)s?(_\w+)?$", narzedzie, re.IGNORECASE):
        return (
            "ask",
            "Odczyt dodatków HA pokazuje ich opcje jawnym tekstem (hasła, klucze API). "
            "Wymaga zgody Dariusza; do logów dodatku użyj ha_get_logs.",
        )
    if jest_ha and not odczyt:
        return "ask", "Ta zmiana w Home Assistant wymaga zgody Dariusza."

    return None


def zapisz_brame(sha):
    d = katalog_git()
    if not d:
        sys.exit("Nie znaleziono repozytorium")
    with open(os.path.join(d, "brama.json"), "w", encoding="utf-8") as f:
        json.dump({"wynik": "PASS", "sha": sha, "czas": int(time.time())}, f)
    print(f"Bramka PASS zapisana dla {sha}")


def main():
    # Na Windowsie domyślne kodowanie konsoli to nie UTF-8: polskie znaki w odpowiedzi
    # i ścieżki w wejściu by się psuły
    for strumien in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(strumien, "reconfigure"):
            strumien.reconfigure(encoding="utf-8")
    if len(sys.argv) == 3 and sys.argv[1] == "zapisz-brame":
        zapisz_brame(sys.argv[2])
        return
    try:
        dane = json.load(sys.stdin)
    except ValueError:
        # Nie wiemy, o co agent prosi - blokujemy (fail-closed)
        print("straz: nieczytelne wejście hooka, blokuję", file=sys.stderr)
        sys.exit(2)
    wynik = sprawdz(dane)
    if wynik:
        odpowiedz(*wynik)


if __name__ == "__main__":
    main()
