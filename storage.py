"""Platform storage adapters. Commands receive validated, typed arguments."""
import base64
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import time

WINDOWS = platform.system() == "Windows"
MIB = 1024 ** 2

def run(*args, accepted=(0,), timeout=7200):
    result = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    if result.returncode not in accepted:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or f"Exit {result.returncode}")
    return result.stdout.strip()

def ps(script):
    script = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; $ErrorActionPreference='Stop'; " + script
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    executable = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                              "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    return run(executable, "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded)

def quote(value):
    return "'" + value.replace("'", "''") + "'"

def disks():
    if WINDOWS:
        result = ps(r"""
        $rows = @(Get-Disk | ForEach-Object {
            $d = $_
            @{
                id=[string]$d.Number; model=$d.FriendlyName; size=$d.Size;
                style=$d.PartitionStyle.ToString().ToLower(); identity=($d.UniqueId + '|' + $d.SerialNumber + '|' + $d.Path);
                readonly=$d.IsReadOnly; protected=($d.IsBoot -or $d.IsSystem -or $d.IsOffline);
                partitions=@(if($d.PartitionStyle -ne 'RAW') {
                    Get-Partition -DiskNumber $d.Number -ErrorAction SilentlyContinue | ForEach-Object {
                        $p=$_; $v=Get-Volume -Partition $p -ErrorAction SilentlyContinue
                        @{
                            id=[string]$p.PartitionNumber; start=$p.Offset; size=$p.Size;
                            fs=[string]$v.FileSystem; label=[string]$v.FileSystemLabel;
                            mount=if($p.DriveLetter -match '[A-Z]'){ [string]$p.DriveLetter + ':\' }else{ '' };
                            free=$v.SizeRemaining; busy=($p.IsBoot -or $p.IsSystem);
                            type=[string]$p.Type
                        }
                    }
                })
            }
        }); ConvertTo-Json -InputObject $rows -Depth 6 -Compress
        """)
        parsed = json.loads(result or "[]")
        return parsed if isinstance(parsed, list) else [parsed]

    raw = json.loads(run("lsblk", "--json", "--bytes", "--tree", "--output",
                         "PATH,TYPE,SIZE,START,LOG-SEC,MODEL,PTTYPE,FSTYPE,LABEL,MOUNTPOINTS,FSAVAIL,RO,SERIAL,WWN,MAJ:MIN,PKNAME"))
    result = []
    for device in raw["blockdevices"]:
        if device["type"] not in {"disk", "loop"}:
            continue
        def occupied(node):
            return any(node.get("mountpoints") or []) or any(occupied(child) for child in node.get("children", []))
        parts = []
        for p in device.get("children", []):
            if p["type"] != "part":
                continue
            parts.append(dict(id=p["path"], start=int(p["start"] or 0) * 512, size=p["size"],
                              fs=p["fstype"] or "", label=p["label"] or "",
                              mount=next((m for m in p["mountpoints"] or [] if m), ""),
                              free=p["fsavail"], busy=bool(occupied(p) or p.get("children")), type=""))
        result.append(dict(id=device["path"], size=device["size"], model=(device["model"] or "").strip(),
                           style={"dos": "mbr", None: "raw"}.get(device["pttype"], device["pttype"]),
                           identity="|".join(str(device[k]) for k in ("serial", "wwn", "maj:min")),
                           readonly=device["ro"], protected=bool(device["fstype"] or occupied(device) or any(
                               node["type"] != "part" or node.get("children")
                               for node in device.get("children", []))),
                           partitions=parts))
    return result

def require(condition, message):
    if not condition:
        raise ValueError(message)

def get_size(args):
    size = int(args.get("size", 0))
    require(0 < size <= 100_000_000, "Größe in MiB angeben.")
    return size * MIB

def part_number(path):
    match = re.search(r"(\d+)$", path)
    require(match, "Partitionsnummer fehlt.")
    return int(match.group(1))

PARTITION_ACTIONS = {"delete", "format", "resize", "label", "active", "letter", "hide", "check", "align", "browse",
                     "wipe-part", "move", "split", "defrag", "repair", "convert-ntfs"}
READ_ONLY = {"check", "align", "smart", "surface", "spaces", "optimize", "browse", "speed"}

def apply(operation):
    current = disks()
    d = next((disk for disk in current if disk["id"] == operation["disk"]), None)
    require(d and d["identity"] == operation["identity"] and d["size"] == operation["disk_size"],
            "Datenträger ist nicht mehr eindeutig identifizierbar.")
    p = next((part for part in d["partitions"] if part["id"] == operation.get("part")), None)
    action = operation["action"]
    args = operation["args"]
    if action in PARTITION_ACTIONS or action in {"clone-part", "optimize"}:
        require(p and [p["start"], p["size"]] == operation.get("geometry"), "Partition hat sich geändert.")
    if action not in READ_ONLY:
        require(not d["protected"] ,
                "Geschützter Datenträger, eingehängtes Volume oder aktiver Speicherverbund.")
        require(not d["readonly"] or action == "unlock", "Der Datenträger ist schreibgeschützt.")
        require(not p or not p["busy"], "Die Partition wird verwendet.")
        require(operation.get("layout") == [[row["id"], row["start"], row["size"]]
                                          for row in d["partitions"]], "Das Datenträgerlayout hat sich geändert.")
    if action in {"create", "resize", "move", "split"}:
        size = p["size"] if action == "move" else get_size(args)
        if action in {"create", "move"}:
            require(d["style"] in {"mbr", "gpt"}, "Datenträger zuerst initialisieren.")
            start = get_size({"size": args.get("start", 1)})
            require(start + size <= d["size"] - MIB, "Der Bereich liegt außerhalb des nutzbaren Platzes.")
            require(all(start + size <= row["start"] or start >= row["start"] + row["size"]
                        for row in d["partitions"]), "Der Bereich überschneidet eine Partition.")
        else:
            start = p["start"]
            require(start + size <= d["size"] - MIB and all(
                row["id"] == p["id"] or start + size <= row["start"] or start >= row["start"] + row["size"]
                for row in d["partitions"]), "Der Bereich überschneidet eine Partition oder das Datenträgerende.")
    else:
        size = start = 0
    fs = str(args.get("fs", "")).lower()
    label = str(args.get("label", ""))
    require(len(label) <= 32 and not label.startswith("-") and all(ord(c) >= 32 for c in label),
            "Ungültige Bezeichnung.")
    style = str(args.get("style", "gpt"))
    require(style in {"mbr", "gpt"}, "Unbekannte Partitionstabelle.")
    if action == "table":
        require(d["style"] in {"mbr", "gpt"} and not d["partitions"], "Nur Datenträger ohne Partitionen können konvertiert werden.")
    if action == "init":
        require(d["style"] == "raw" and not d["partitions"], "Nur leere, uninitialisierte Datenträger.")
    if action == "speed":
        require(not WINDOWS, "Lesetest ist unter Linux verfügbar.")
        limit = min(d["size"], 256 * MIB)
        started = time.monotonic()
        total = 0
        with open(d["id"], "rb", buffering=0) as source:
            while total < limit:
                chunk = source.read(min(limit - total, 4 * MIB))
                if not chunk:
                    break
                total += len(chunk)
        elapsed = max(time.monotonic() - started, 0.001)
        return f"{total / MIB:.0f} MiB in {elapsed:.2f} s gelesen ({total / MIB / elapsed:.1f} MiB/s, Betriebssystemcache möglich)."
    if action == "browse":
        require(p["mount"] and os.path.isdir(p["mount"]), "Die Partition ist nicht eingehängt.")
        if WINDOWS:
            os.startfile(p["mount"])
        else:
            subprocess.Popen(["xdg-open", p["mount"]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return "Dateimanager geöffnet."
    if WINDOWS:
        return windows_action(d, p, action, args, size, start, fs, label, style)
    return linux_action(d, p, action, args, size, start, fs, label, style, current)

def windows_action(d, p, action, args, size, start, fs, label, style):
    disk = int(d["id"])
    letter = ""
    part = f"-DiskNumber {disk} -PartitionNumber {int(p['id'])}" if p else ""
    target = f"Get-Partition {part}"
    volume = f"{target} | Get-Volume"
    if action == "format":
        require(fs in {"ntfs", "exfat", "fat32", "refs"}, "Dateisystem wird unter Windows nicht angeboten.")
        cluster = int(args.get("cluster") or 0)
        require(not cluster or cluster in {512, 1024, 2048, 4096, 8192, 16384, 32768, 65536}, "Ungültige Clustergröße.")
        option = f" -AllocationUnitSize {cluster}" if cluster else ""
        return ps(f"{volume} | Format-Volume -FileSystem {fs} -NewFileSystemLabel {quote(label)}{option} -Force -Confirm:$false")
    if action in {"letter", "convert-ntfs"}:
        letter = str(args.get("letter", "")).upper()
        if action == "convert-ntfs":
            require(re.fullmatch(r"[A-Z]:\\", p["mount"]), "Ein Laufwerksbuchstabe ist erforderlich.")
            return run("convert.exe", p["mount"][:2], "/fs:ntfs", timeout=600)
        require(re.fullmatch(r"[A-Z]", letter), "Einen einzelnen Buchstaben eingeben.")
    if action in {"active", "hide"}:
        require(action != "active" or d["style"] == "mbr", "Das Aktiv-Attribut setzt MBR voraus.")
    commands = {
        "table": f"Set-Disk -Number {disk} -PartitionStyle {style}",
        "init": f"Initialize-Disk -Number {disk} -PartitionStyle {style}",
        "create": f"New-Partition -DiskNumber {disk} -Offset {start} -Size {size} -AssignDriveLetter",
        "delete": f"Remove-Partition {part} -Confirm:$false",
        "delete-all": f"Clear-Disk -Number {disk} -RemoveData -Confirm:$false",
        "resize": f"Resize-Partition {part} -Size {size}",
        "label": f"{volume} | Set-Volume -NewFileSystemLabel {quote(label)}",
        "active": f"Set-Partition {part} -IsActive $" + ("false" if args.get("toggle") else "true"),
        "hide": f"Set-Partition {part} -IsHidden $" + ("false" if args.get("toggle") else "true"),
        "letter": f"Set-Partition {part} -NewDriveLetter {letter}",
        "lock": f"Set-Disk -Number {disk} -IsReadOnly $true",
        "unlock": f"Set-Disk -Number {disk} -IsReadOnly $false",
        "check": f"{volume} | Repair-Volume -Scan",
        "repair": f"{volume} | Repair-Volume -SpotFix",
        "defrag": f"{volume} | Optimize-Volume -Defrag -Verbose",
        "align": f"{target} | Select-Object Offset,@{{n='4KiB aligned';e={{($_.Offset % 4096) -eq 0}}}} | Format-List",
        "spaces": "Get-StoragePool | Format-Table; Get-VirtualDisk | Format-Table",
        "smart": "Get-PhysicalDisk | Get-StorageReliabilityCounter | Format-List",
        "optimize": f"{volume} | Optimize-Volume -Analyze -Verbose",
    }
    require(action in commands, "Diese Aktion ist unter Windows nicht verfügbar.")
    return ps(commands[action])

def linux_action(d, p, action, args, size, start, fs, label, style, current):
    path = d["id"]
    node = p["id"] if p else ""
    number = str(part_number(node)) if p else ""
    parted = ["parted", "--script", "--align", "optimal", path]
    if action == "create":
        return run(*parted, "unit", "B", "mkpart", "primary", str(start), str(start + size - 1))
    if action in {"init", "table"}:
        return run(*parted, "mklabel", {"mbr": "msdos", "gpt": "gpt"}[style])
    if action == "delete":
        return run(*parted, "rm", number)
    if action == "delete-all":
        return run("sfdisk", "--lock", "--delete", path)
    if action == "format":
        tools = {"ext4": ("mkfs.ext4", "-L"), "ext3": ("mkfs.ext3", "-L"),
                 "ext2": ("mkfs.ext2", "-L"), "vfat": ("mkfs.fat", "-n"),
                 "exfat": ("mkfs.exfat", "-L"), "ntfs": ("mkfs.ntfs", "-L")}
        fs = "vfat" if fs == "fat32" else fs
        require(fs in tools, "Dateisystem wird unter Linux nicht angeboten.")
        command, flag = tools[fs]
        return run(command, *(["-F", "32"] if fs == "vfat" else []), *([flag, label] if label else []), node)
    if action == "split":
        require(d["style"] == "gpt" and p["start"] % MIB == 0 and p["size"] - size >= 2 * MIB,
                "Aufteilen benötigt GPT, einen MiB-ausgerichteten Anfang und mindestens 2 MiB Restplatz.")
        require(p["start"] + p["size"] <= d["size"] - MIB, "Am Datenträgerende fehlt Platz für die Tabelle.")
        require(len(d["partitions"]) < 128, "Kein freier GPT-Eintrag.")
        linux_action(d, p, "resize", args, size, start, fs, label, style, current)
        try:
            return run(*parted, "unit", "B", "mkpart", "primary",
                       str(start + size), str(start + p["size"] - 1))
        except RuntimeError as error:
            raise RuntimeError(f"Die ursprüngliche Partition wurde verkleinert. Die neue Partition konnte nicht angelegt werden. {error}") from error
    if action == "resize":
        require(p["fs"] in {"ext2", "ext3", "ext4"}, "Offline-Größenänderung ist für ext2/3/4 verfügbar.")
        run("e2fsck", "-f", "-p", node, accepted=(0, 1))
        if size < p["size"]:
            run("resize2fs", node, f"{size // MIB}M")
            # sfdisk updates the table without parted's interactive shrink prompt.
            resize_linux(path, number, size)
        elif size > p["size"]:
            resize_linux(path, number, size)
            run("resize2fs", node)
        return ""
    if action == "move":
        require(d["style"] == "gpt", "Verschieben ist für GPT-Datenträger verfügbar.")
        sector = int(run("blockdev", "--getss", path))
        require(start % sector == 0 and size % sector == 0, "Bereich liegt nicht auf einer Sektorgrenze.")
        copy_blocks(node, path, size, offset=start)
        update_linux_partition(path, number, f"{start // sector}, {size // sector}")
        return "Partition verschoben. Die alten Datenblöcke sind überschreibbar."
    if action == "repair":
        require(p["fs"] in {"ext2", "ext3", "ext4"}, "Offline-Reparatur ist für ext2/3/4 verfügbar.")
        return run("e2fsck", "-p", node, accepted=(0, 1))
    if action == "label":
        commands = {"ext2": "e2label", "ext3": "e2label", "ext4": "e2label",
                    "ntfs": "ntfslabel", "vfat": "fatlabel", "exfat": "exfatlabel"}
        require(p["fs"] in commands, "Keine Label-Funktion für dieses Dateisystem.")
        return run(commands[p["fs"]], node, label)
    if action == "check":
        require(not p["busy"], "Die Partition vorher aushängen.")
        commands = {"ext2": "e2fsck", "ext3": "e2fsck", "ext4": "e2fsck",
                    "vfat": "fsck.fat", "exfat": "fsck.exfat"}
        require(p["fs"] in commands, "Keine Offline-Prüfung für dieses Dateisystem.")
        return run(commands[p["fs"]], "-n", node, accepted=(0, 1, 4))
    if action == "align":
        return run(*parted, "align-check", "optimal", number)
    if action in {"active", "hide"}:
        require(d["style"] == "mbr", "Dieses Flag setzt MBR voraus.")
        return run(*parted, "set", number, "boot" if action == "active" else "hidden",
                   "off" if args.get("toggle") else "on")
    if action in {"lock", "unlock"}:
        return run("blockdev", "--setro" if action == "lock" else "--setrw", path)
    if action == "smart":
        return run("smartctl", "-a", path, accepted=tuple(range(0, 256, 8)))
    if action == "surface":
        require(not d["protected"], "Den Datenträger vor dem Oberflächentest aushängen.")
        return run("badblocks", "-s", "-b", "4096", path)
    if action == "optimize":
        require(p and p["mount"] and p["fs"] == "ext4", "e4defrag-Analyse benötigt ein eingehängtes ext4-Volume.")
        return run("e4defrag", "-c", p["mount"])
    if action in {"wipe", "wipe-part"}:
        return copy_blocks(os.devnull, node if p and action == "wipe-part" else path,
                           p["size"] if p and action == "wipe-part" else d["size"], zero=True)
    if action in {"clone", "clone-part"}:
        dest = next((disk for disk in current if disk["id"] == args.get("target")), None)
        require(dest and dest["id"] != path and not dest["protected"] and not dest["readonly"] and not d["protected"],
                "Quelle und Ziel müssen unterschiedliche, inaktive Datenträger sein.")
        require(dest["identity"] == args.get("target_identity") and dest["size"] == args.get("target_size"),
                "Der Zieldatenträger hat sich geändert.")
        require(dest["identity"].split("|")[-1] != d["identity"].split("|")[-1],
                "Quelle und Ziel verweisen auf dasselbe Blockgerät.")
        if action == "clone":
            require(dest["size"] == d["size"], "Sektorklon benötigt ein gleich großes Ziel.")
            return copy_blocks(path, dest["id"], d["size"])
        target = next((item for item in dest["partitions"] if item["id"] == args.get("target_part")), None)
        require(p and target and not target["busy"] and target["size"] >= p["size"] and
                [target["start"], target["size"]] == args.get("target_geometry"),
                "Eine passende Zielpartition auswählen.")
        return copy_blocks(node, target["id"], p["size"])
    if action == "spaces":
        return run("lsblk", "--output", "NAME,TYPE,SIZE,FSTYPE,MOUNTPOINTS")
    raise ValueError("Diese Aktion ist unter Linux nicht verfügbar.")

def resize_linux(path, number, size):
    sector_size = int(run("blockdev", "--getss", path))
    require(size % sector_size == 0, "Größe passt nicht zur Sektorgröße.")
    update_linux_partition(path, number, f", {size // sector_size}")

def update_linux_partition(path, number, fields):
    result = subprocess.run(["sfdisk", "--lock", "-N", number, path],
                            input=fields + "\n", text=True, capture_output=True, timeout=60)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())
    if shutil.which("udevadm"):
        run("udevadm", "settle")

def copy_blocks(source, target, total, zero=False, offset=0):
    remaining = total
    block_size = 4 * MIB
    zeros = bytes(block_size) if zero else b""
    with open(source, "rb") as reader, open(target, "r+b", buffering=0) as writer:
        require(stat.S_ISBLK(os.fstat(writer.fileno()).st_mode), "Ziel ist kein Blockgerät.")
        if not zero:
            require(os.fstat(reader.fileno()).st_rdev != os.fstat(writer.fileno()).st_rdev,
                    "Quelle und Ziel sind identisch.")
        writer.seek(offset)
        while remaining:
            count = min(block_size, remaining)
            data = zeros[:count] if zero else reader.read(count)
            if len(data) != count or writer.write(data) != count:
                raise OSError("Unvollständiger Lese- oder Schreibvorgang.")
            remaining -= count
        os.fsync(writer.fileno())
    return f"{total:,} Bytes geschrieben."
