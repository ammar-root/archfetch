# archfetch

A small system information tool for Linux, written in plain Python with **no third-party dependencies**.

`archfetch` reads `/proc` and `/etc/os-release` directly, so it starts instantly and works on any Linux system. On Arch Linux it also reports the number of installed `pacman` packages.

## Example

Real output from a run on a non-Arch host, which shows the graceful fallback for the package count:

```
sandbox@modal
-------------
    /\      OS       Ubuntu 22.04.5 LTS
   /  \     Kernel   7.3.4
  / /\ \    Uptime   57s
 / /  \ \   Packages n/a
/_/    \_\  Shell    bash
            Desktop  tty
            Terminal xterm
            CPU      Intel(R) Xeon(R) Platinum 8375C CPU @ 2.90GHz
            Memory   254.6 MiB / 1.9 GiB (12.8%)
            Disk     7.7 GiB / 504.0 GiB
            Python   3.10.12
```

On Arch the `Packages` line shows the real count, e.g. `Packages 1187`.

## Install

```bash
git clone https://github.com/ammar-root/archfetch.git
cd archfetch
python3 archfetch.py
```

Put it on your `PATH`:

```bash
install -Dm755 archfetch.py ~/.local/bin/archfetch
```

Or install it as a package (adds an `archfetch` command):

```bash
python3 -m pip install --user .
```

## Usage

| Flag | Meaning |
| --- | --- |
| `--json` | Print the collected data as JSON, for scripts and status bars |
| `--no-logo` | Print the information without the ASCII logo |
| `--no-color` | Disable ANSI colors (colors are also disabled when output is piped, or when `NO_COLOR` is set) |
| `--version` | Print the version |

## What it reports

- User and hostname
- OS name from `/etc/os-release`
- Kernel release
- Uptime from `/proc/uptime`
- Installed package count (`pacman -Qq`, Arch only)
- Login shell, desktop/session type, `$TERM`
- CPU model from `/proc/cpuinfo`
- Memory used / total, from `/proc/meminfo` (used = total - available)
- Disk usage of `/`
- Python version

## Tests

```bash
python3 -m unittest -v
```

19 tests cover the parsers, the formatters, collection against a fake `/proc` tree (missing files, malformed values), rendering, and the JSON output path.

## Requirements

- Linux (any distribution; Arch-specific data degrades to `n/a`)
- Python 3.9 or newer

## License

MIT. See [LICENSE](LICENSE).
