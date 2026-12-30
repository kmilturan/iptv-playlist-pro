import argparse
import json
import os
import re
import shutil
import ssl
import subprocess
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from urllib.parse import urlparse

USER_AGENT = "VLC/3.0.20 LibVLC/3.0.20"

EXTINF_ENTRY_PATTERN = re.compile(r"(#EXTINF:[^\r\n]+)\r?\n(https?://[^\s\r\n]+)")
RES_IN_NAME_PATTERN = re.compile(r"\(\d{3,4}[pP]\)|\(\d{3,4}x\d{3,4}\)|\b\d{3,4}x\d{3,4}\b")
GROUP_PATTERN = re.compile(r'group-title="([^"]*)"', re.IGNORECASE)


def canonical_url(url: str) -> str:
    parsed = urlparse(url.strip())
    return f"{parsed.netloc.lower()}{parsed.path.rstrip('/').lower()}"


def split_extinf_name(extinf_line: str) -> tuple[str, str]:
    """#EXTINF satırını (prefix_ve_virgül, kanal_adı) şeklinde tırnak farkındalığıyla ayırır."""
    in_quotes = False
    last_comma = -1
    for i, ch in enumerate(extinf_line):
        if ch == '"':
            in_quotes = not in_quotes
        elif ch == "," and not in_quotes:
            last_comma = i
    if last_comma == -1:
        return extinf_line.rstrip(), ""
    return extinf_line[: last_comma + 1], extinf_line[last_comma + 1 :].strip()


def append_resolution(extinf_line: str, width: int, height: int) -> str:
    """Kanal adında çözünürlük etiketi yoksa sona ekler (satırın tamamında 'x' aramaz!)."""
    prefix, name = split_extinf_name(extinf_line)
    if not name or RES_IN_NAME_PATTERN.search(name):
        return extinf_line.rstrip()
    return f"{prefix}{name} ({width}x{height})"


def http_precheck(url: str, timeout: int) -> tuple[str, str]:
    """Hızlı HTTP/M3U8 erişilebilirlik testi.

    Dönüş status değerleri:
      - 'ok'           : HTTP 2xx ve boş olmayan / geçerli yayın yanıtı
      - 'geo_blocked'  : HTTP 403 / 451 (büyük olasılıkla ülke/IP kısıtı)
      - 'broken'       : 404, DNS hatası, zaman aşımı, HTML hata sayfası vb.
    """
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "*/*",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status_code = getattr(resp, "status", 200)
            if status_code >= 400:
                return ("geo_blocked" if status_code in (403, 451) else "broken"), f"HTTP {status_code}"
            content_type = (resp.headers.get("Content-Type") or "").lower()
            sample = resp.read(2048).decode("utf-8", errors="ignore").lstrip()
            if not sample and "video" not in content_type and "mpegurl" not in content_type:
                return "broken", "empty response"
            lower_sample = sample.lower()
            if lower_sample.startswith("<!doctype html") or lower_sample.startswith("<html"):
                return "broken", "html response"
            if url.lower().split("?")[0].endswith(".m3u8") and "#extm3u" not in lower_sample:
                # Bazı sunucular yönlendirme veya farklı MIME döndürebilir; ffprobe'a bırakmak için
                # belirgin bir metin hatası yoksa sadece şüpheli saymayalım.
                if len(sample) < 400 and ("error" in lower_sample or "not found" in lower_sample):
                    return "broken", "invalid m3u8"
            return "ok", f"HTTP {status_code}"
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 451):
            return "geo_blocked", f"HTTP {exc.code}"
        return "broken", f"HTTP {exc.code}"
    except ssl.SSLError as exc:
        return "broken", f"SSL error: {exc.reason}"
    except Exception as exc:
        return "broken", str(exc)[:80]


def ffprobe_check(url: str, timeout: int) -> tuple[str, str, tuple[int, int] | None]:
    """ffprobe ile gerçek video akışı ve çözünürlük doğrulaması yapar."""
    timeout_us = str(int(timeout * 1_000_000))
    cmd = [
        "ffprobe",
        "-v", "error",
        "-user_agent", USER_AGENT,
        "-rw_timeout", timeout_us,
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height",
        "-of", "csv=p=0:s=x",
        url,
    ]
    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout + 3,
        )
        stdout = result.stdout.strip()
        stderr = result.stderr.strip()

        if result.returncode == 0 and stdout:
            first_line = stdout.splitlines()[0].strip()
            parts = first_line.split("x")
            if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                return "working", "ffprobe ok", (int(parts[0]), int(parts[1]))
            return "working", "ffprobe ok (no dims)", None

        low_err = stderr.lower()
        if "403 forbidden" in low_err or "451" in low_err:
            return "geo_blocked", "ffprobe HTTP 403/451", None
        return "broken", (stderr[:100] or f"rc={result.returncode}"), None
    except subprocess.TimeoutExpired:
        return "broken", "ffprobe timeout", None
    except Exception as exc:
        return "broken", str(exc)[:80], None


def validate_entry(
    entry: tuple[str, str],
    use_ffprobe: bool,
    timeout: int,
) -> dict:
    extinf, url = entry
    _, name = split_extinf_name(extinf)
    group_match = GROUP_PATTERN.search(extinf)
    group = group_match.group(1) if group_match else "Digər Kanallar"

    # Aşama 1: Hızlı HTTP kontrolü
    pre_status, pre_reason = http_precheck(url, timeout=timeout)
    if pre_status == "broken":
        return {
            "extinf": extinf.rstrip(),
            "url": url,
            "name": name,
            "group": group,
            "status": "broken",
            "reason": pre_reason,
            "resolution": None,
        }
    if pre_status == "geo_blocked":
        return {
            "extinf": extinf.rstrip(),
            "url": url,
            "name": name,
            "group": group,
            "status": "geo_blocked",
            "reason": pre_reason,
            "resolution": None,
        }

    # Aşama 2: ffprobe mevcutsa gerçek akış doğrulaması
    if use_ffprobe:
        fp_status, fp_reason, dims = ffprobe_check(url, timeout=timeout)
        final_extinf = append_resolution(extinf, dims[0], dims[1]) if dims else extinf.rstrip()
        return {
            "extinf": final_extinf,
            "url": url,
            "name": name,
            "group": group,
            "status": fp_status,
            "reason": fp_reason,
            "resolution": f"{dims[0]}x{dims[1]}" if dims else None,
        }

    return {
        "extinf": extinf.rstrip(),
        "url": url,
        "name": name,
        "group": group,
        "status": "working",
        "reason": pre_reason,
        "resolution": None,
    }


def load_entries(input_path: str) -> list[tuple[str, str]]:
    with open(input_path, "r", encoding="utf-8") as f:
        content = f.read()

    raw_matches = EXTINF_ENTRY_PATTERN.findall(content)
    seen: set[str] = set()
    unique_entries: list[tuple[str, str]] = []
    for extinf, url in raw_matches:
        url = url.strip()
        key = canonical_url(url)
        if key not in seen:
            seen.add(key)
            unique_entries.append((extinf.rstrip(), url))
    return unique_entries


def write_playlist_atomic(output_path: str, results: list[dict]) -> None:
    tmp_path = f"{output_path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        f.write("#EXTM3U\n")
        for item in results:
            f.write(f"{item['extinf']}\n{item['url']}\n")
    os.replace(tmp_path, output_path)


def validate_and_update_playlist(
    input_path: str = "playlist_all.m3u",
    output_path: str = "playlist.m3u",
    report_path: str = "validation_report.json",
    workers: int = 12,
    timeout: int = 6,
    include_geoblocked: bool = False,
    min_working: int = 1,
    disable_ffprobe: bool = False,
) -> dict:
    if not os.path.exists(input_path):
        fallback = output_path if os.path.exists(output_path) else None
        if not fallback:
            raise FileNotFoundError(f"{input_path} bulunamadı. Önce update_playlist.py çalıştırılmalı.")
        input_path = fallback

    entries = load_entries(input_path)
    has_ffprobe = (not disable_ffprobe) and (shutil.which("ffprobe") is not None)
    mode = "http+ffprobe" if has_ffprobe else "http-only"

    print(f"Girdi: {input_path} | Tekil kanal: {len(entries)} | Mod: {mode} | İşçi: {workers} | Timeout: {timeout}s")

    if not entries:
        print("Kontrol edilecek kanal yok; mevcut çıktı dosyası korunuyor.")
        return {}

    # Sırayı korumak için index bazlı sonuç dizisi
    results: list[dict | None] = [None] * len(entries)
    with ThreadPoolExecutor(max_workers=max(1, workers)) as executor:
        future_map = {
            executor.submit(validate_entry, entry, has_ffprobe, timeout): idx
            for idx, entry in enumerate(entries)
        }
        for done_count, future in enumerate(as_completed(future_map), start=1):
            idx = future_map[future]
            try:
                res = future.result()
            except Exception as exc:
                extinf, url = entries[idx]
                _, name = split_extinf_name(extinf)
                res = {
                    "extinf": extinf,
                    "url": url,
                    "name": name,
                    "group": "Digər Kanallar",
                    "status": "broken",
                    "reason": str(exc)[:80],
                    "resolution": None,
                }
            results[idx] = res
            if done_count % 50 == 0 or done_count == len(entries):
                print(f"  İlerleme: {done_count}/{len(entries)}")

    ordered = [r for r in results if r is not None]
    working = [r for r in ordered if r["status"] == "working"]
    geo_blocked = [r for r in ordered if r["status"] == "geo_blocked"]
    broken = [r for r in ordered if r["status"] == "broken"]

    kept = [
        r for r in ordered
        if r["status"] == "working" or (include_geoblocked and r["status"] == "geo_blocked")
    ]

    group_counts = Counter(r["group"] for r in kept)
    geo_names = sorted({r["name"] for r in geo_blocked if r["name"]})
    report = {
        "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "mode": mode,
        "include_geoblocked": include_geoblocked,
        "total_checked": len(ordered),
        "working": len(working),
        "geo_blocked": len(geo_blocked),
        "broken_removed": len(broken),
        "kept": len(kept),
        "groups": dict(sorted(group_counts.items())),
        "geo_blocked_channels": geo_names,
        "updated_output": False,
    }

    if len(working) >= min_working:
        write_playlist_atomic(output_path, kept)
        report["updated_output"] = True
        print(f"Güncellendi: {output_path} ({len(kept)} kanal yazıldı)")
    else:
        print(
            f"UYARI: Çalışan kanal sayısı ({len(working)}) eşik değerinin ({min_working}) altında. "
            f"Mevcut {output_path} dosyası korundu!"
        )

    if report_path:
        tmp_report = f"{report_path}.tmp"
        with open(tmp_report, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp_report, report_path)

    print(
        f"Özet -> Çalışan: {len(working)} | Geo-blocked/403: {len(geo_blocked)} | "
        f"Kırık: {len(broken)} | Korunan: {len(kept)}"
    )
    return report


def main():
    parser = argparse.ArgumentParser(description="Paralel ve güvenli IPTV yayın doğrulayıcı")
    parser.add_argument("--input", default="playlist_all.m3u", help="Doğrulanacak M3U dosyası")
    parser.add_argument("--output", default="playlist.m3u", help="Çalışan kanalların yazılacağı M3U dosyası")
    parser.add_argument("--report", default="validation_report.json", help="Özet JSON raporu yolu")
    parser.add_argument("--workers", type=int, default=12, help="Paralel kontrol iş parçacığı sayısı")
    parser.add_argument("--timeout", type=int, default=6, help="Kanal başına zaman aşımı (saniye)")
    parser.add_argument(
        "--include-geoblocked",
        action="store_true",
        help="HTTP 403/451 (coğrafi kısıt olası) kanalları da çıktıya dahil et",
    )
    parser.add_argument(
        "--min-working",
        type=int,
        default=1,
        help="Çıktı dosyasını ezmek için gereken minimum çalışan kanal sayısı",
    )
    parser.add_argument(
        "--no-ffprobe",
        action="store_true",
        help="ffprobe yerine sadece hızlı HTTP/M3U8 doğrulaması yap",
    )
    args = parser.parse_args()

    validate_and_update_playlist(
        input_path=args.input,
        output_path=args.output,
        report_path=args.report,
        workers=args.workers,
        timeout=args.timeout,
        include_geoblocked=args.include_geoblocked,
        min_working=args.min_working,
        disable_ffprobe=args.no_ffprobe,
    )


if __name__ == "__main__":
    main()
