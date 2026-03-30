#!/usr/bin/env python3
"""
rshell.py — A Unix shell built in Python
Supports: command execution, built-ins (cd, exit, help),
          pipes (|), and redirection (>, <, >>)
"""

import os
import sys
import subprocess
import shlex

command_history = []

# Built-in commands

def builtin_cd(args):
    """Change directory. Usage: cd [path]"""
    if len(args) == 0:
        # No argument → go to home directory
        target = os.path.expanduser("~")
    else:
        target = args[0]

    try:
        os.chdir(target)
    except FileNotFoundError:
        print(f"rshell: cd: {target}: No such file or directory")
    except NotADirectoryError:
        print(f"rshell: cd: {target}: Not a directory")
    except PermissionError:
        print(f"rshell: cd: {target}: Permission denied")


def builtin_exit(args):
    """Exit the shell. Usage: exit [code]"""
    if args:
        code = int(args[0])
    else:
        code = 0
    print("See you later, Soldier!")
    sys.exit(code)


def builtin_help(args):
    """Show help for built-in commands."""
    print("""
rshell — Built-in Commands
──────────────────────────
  cd [path]     Change directory (default: home)
  exit [code]   Exit the shell
  help          Show this help message
  hello         Print a friendly greeting
  clear         Clear the terminal screen
  about         Show info about rshell and its creator
  history       Show your last 10 commands

Features:
  |             Pipe output of one command into another
                  e.g. ls | grep .py
  >             Redirect output to a file (overwrite)
                  e.g. echo hello > out.txt
  >>            Redirect output to a file (append)
                  e.g. echo world >> out.txt
  <             Read input from a file
                  e.g. sort < names.txt
""")

def builtin_hello(args):
    """Print a greeting text."""
    print("Hello! Welcome to rshell, built by Rafia Authoi.")

def builtin_clear(args):
    """Clear the terminal screen."""
    os.system('cls' if os.name == 'nt' else 'clear')

def builtin_about(args):
    """Show detailed info about rshell and its creator."""
    print("""
  rshell — built by Rafia Authoi
  ──────────────────────────────
  WMU '27 | CIS & Cybersecurity
  Kalamazoo, MI

  A Unix-style shell built in Python.
  github.com/rafiaauthoi
""")

def builtin_history(args):
    """Show the last 10 commands."""
    if not command_history:
        print("No commands in history yet.")
        return
    print("\nCommand History:")
    for i, cmd in enumerate(command_history[-10:], 1):
        print(f"  {i}. {cmd}")
    print()

# Map built-in names to their functions
BUILTINS = {
    "cd":   builtin_cd,
    "exit": builtin_exit,
    "help": builtin_help,
    "hello": builtin_hello,
    "clear": builtin_clear,
    "about": builtin_about,
    "history": builtin_history,
}


# ─── Redirection helpers ──────────────────────────────────────────────────────

def parse_redirects(tokens):
    """
    Strip redirection tokens from a token list and return:
      (clean_tokens, stdin_file, stdout_file, append_mode)
    """
    clean = []
    stdin_file = None
    stdout_file = None
    append_mode = False

    i = 0
    while i < len(tokens):
        token = tokens[i]
        if token == ">>" and i + 1 < len(tokens):
            stdout_file = tokens[i + 1]
            append_mode = True
            i += 2
        elif token == ">" and i + 1 < len(tokens):
            stdout_file = tokens[i + 1]
            append_mode = False
            i += 2
        elif token == "<" and i + 1 < len(tokens):
            stdin_file = tokens[i + 1]
            i += 2
        else:
            clean.append(token)
            i += 1

    return clean, stdin_file, stdout_file, append_mode


# ─── Command execution ────────────────────────────────────────────────────────

def run_single_command(tokens, stdin=None, stdout=None):
    """
    Run one command (no pipes). Handles built-ins and external programs.
    stdin / stdout are open file objects or None (meaning inherit).
    Returns the subprocess.Popen object, or None for built-ins.
    """
    if not tokens:
        return None

    tokens, stdin_file, stdout_file, append_mode = parse_redirects(tokens)

    if not tokens:
        return None

    # Open redirect files if specified
    if stdin_file:
        try:
            stdin = open(stdin_file, "r")
        except FileNotFoundError:
            print(f"rshell: {stdin_file}: No such file or directory")
            return None

    if stdout_file:
        mode = "a" if append_mode else "w"
        stdout = open(stdout_file, mode)

    cmd = tokens[0]
    args = tokens[1:]

    # Check for built-in commands (they can't participate in pipes)
    if cmd in BUILTINS:
        BUILTINS[cmd](args)
        return None

    # External command
    try:
        proc = subprocess.Popen(
            tokens,
            stdin=stdin,
            stdout=stdout,
        )
        return proc
    except FileNotFoundError:
        print(f"rshell: {cmd}: command not found")
        return None
    except PermissionError:
        print(f"rshell: {cmd}: Permission denied")
        return None


def run_pipeline(pipeline_tokens):
    """
    Execute a list of command token-lists connected by pipes.
    e.g. [['ls', '-la'], ['grep', '.py']]
    """
    if len(pipeline_tokens) == 1:
        # No pipe — simple command
        proc = run_single_command(pipeline_tokens[0])
        if proc:
            proc.wait()
        return

    procs = []
    prev_stdout = None

    for i, tokens in enumerate(pipeline_tokens):
        is_last = (i == len(pipeline_tokens) - 1)

        stdout = None if is_last else subprocess.PIPE

        # For all but the first command, feed the previous command's stdout
        stdin = prev_stdout

        # Strip redirects from this segment
        clean_tokens, stdin_file, stdout_file, append_mode = parse_redirects(tokens)

        if not clean_tokens:
            break

        cmd = clean_tokens[0]
        args = clean_tokens[1:]

        if cmd in BUILTINS:
            # Built-ins mid-pipe aren't fully supported; run them isolated
            BUILTINS[cmd](args)
            prev_stdout = None
            continue

        try:
            proc = subprocess.Popen(
                clean_tokens,
                stdin=stdin,
                stdout=stdout,
            )
            procs.append(proc)
            prev_stdout = proc.stdout
        except FileNotFoundError:
            print(f"rshell: {cmd}: command not found")
            break
        except PermissionError:
            print(f"rshell: {cmd}: Permission denied")
            break

    # Wait for all processes to finish
    for proc in procs:
        proc.wait()


# ─── Input parsing ────────────────────────────────────────────────────────────

def parse_input(line):
    """
    Tokenize the input line and split on pipe symbols.
    Returns a list of token lists, one per pipeline stage.
    e.g. "ls -la | grep .py" → [['ls', '-la'], ['grep', '.py']]
    """
    try:
        tokens = shlex.split(line)   # Handles quoted strings correctly
    except ValueError as e:
        print(f"rshell: parse error: {e}")
        return []

    # Split on "|" to get pipeline stages
    pipeline = []
    current = []
    for token in tokens:
        if token == "|":
            if current:
                pipeline.append(current)
            current = []
        else:
            current.append(token)
    if current:
        pipeline.append(current)

    return pipeline


# ─── Main loop ────────────────────────────────────────────────────────────────

def get_prompt():
    """Build the shell prompt showing the current directory."""
    cwd = os.getcwd()
    home = os.path.expanduser("~")
    # Replace home path with ~ for a cleaner display
    if cwd.startswith(home):
        cwd = "~" + cwd[len(home):]
    return f"\033[1;32rshell\033[0m:\033[1;34m{cwd}\033[0m$ "


def main():
    print("Welcome to rshell! Type 'help' for available commands.\n")

    while True:
        try:
            line = input(get_prompt()).strip()
            if line:
                command_history.append(line)
        except EOFError:
            # Ctrl+D
            print("\nSee you later, Soldier!")
            break
        except KeyboardInterrupt:
            # Ctrl+C — start a new line like bash does
            print()
            continue

        if not line:
            continue

        pipeline = parse_input(line)
        if pipeline:
            run_pipeline(pipeline)


if __name__ == "__main__":
    main()
