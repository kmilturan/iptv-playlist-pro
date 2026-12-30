import argparse
import os
import re
import unicodedata
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

USER_AGENT = "VLC/3.0.20 LibVLC/3.0.20"

GROUP_ORDER = [
    "Azerbaycan",
    "Turkiye - Esas",
    "Xeber",
    "Idman",
    "Kino ve Eylence",
    "Usaq ve Senedli",
    "Musiqi",
    "Digər Kanallar",
]

# Tüm eşleşme anahtarları normalize_text() ile karşılaştırılır (küçük harf, aksansız, İ/I/ı -> i, ə -> e)
MASTER_CHANNELS = {
    # Azerbaycan
    "aztv": {"name": "AzTV", "group": "Azerbaycan", "tvg_id": "AzTV.az", "matches": ["aztv", "az tv", "azerbaijan tv"]},
    "itv": {"name": "İTV HD", "group": "Azerbaycan", "tvg_id": "ITV.az", "matches": ["itv", "itv hd", "ictimai tv", "ictimai"]},
    "baku tv": {"name": "Baku TV", "group": "Azerbaycan", "tvg_id": "BakuTV.az", "matches": ["baku tv", "bakutv", "baku.tv", "baku-tv"]},
    "xezer tv": {"name": "Xəzər TV", "group": "Azerbaycan", "tvg_id": "KhazarTV.az", "matches": ["xezer tv", "khazar tv", "xezer"]},
    "arb tv": {"name": "ARB TV", "group": "Azerbaycan", "tvg_id": "ARBTv.az", "matches": ["arb tv", "arb hd", "azad azerbaycan"]},
    "arb 24": {"name": "ARB 24", "group": "Xeber", "tvg_id": "ARB24.az", "matches": ["arb 24", "arb24"]},
    "azad tv": {"name": "Azad TV", "group": "Azerbaycan", "tvg_id": "ATV.az", "matches": ["azad tv", "atv azerbaijan", "atv az"]},
    "space tv": {"name": "Space TV", "group": "Azerbaycan", "tvg_id": "SpaceTV.az", "matches": ["space tv", "spacetv"]},
    "medeniyyet tv": {"name": "Mədəniyyət TV", "group": "Azerbaycan", "tvg_id": "MedeniyyetTV.az", "matches": ["medeniyyet tv", "medeniyyet"]},
    "real tv": {"name": "Real TV", "group": "Xeber", "tvg_id": "RealTV.az", "matches": ["real tv", "realtv"]},
    "cbc": {"name": "CBC TV", "group": "Xeber", "tvg_id": "CBC.az", "matches": ["cbc tv", "cbc"]},
    "dunya tv": {"name": "Dünya TV", "group": "Azerbaycan", "tvg_id": "DunyaTV.az", "matches": ["dunya tv", "dunyatv"]},
    "kepez tv": {"name": "Kəpəz TV", "group": "Azerbaycan", "tvg_id": "KepezTV.az", "matches": ["kepez tv", "kapaz tv"]},
    "el tv": {"name": "EL TV", "group": "Azerbaycan", "tvg_id": "ELTV.az", "matches": ["el tv", "eltv"]},
    "kanal s": {"name": "Kanal S", "group": "Azerbaycan", "tvg_id": "KanalS.az", "matches": ["kanal s", "kanals"]},
    "show plus tv": {"name": "Show Plus TV", "group": "Azerbaycan", "tvg_id": "ShowPlus.az", "matches": ["show plus tv", "show plus"]},
    "ayaz tv": {"name": "Ayaz TV", "group": "Azerbaycan", "tvg_id": "AyazTV.az", "matches": ["ayaz tv"]},
    "ses tv": {"name": "Səs TV", "group": "Azerbaycan", "tvg_id": "SesTV.az", "matches": ["ses tv"]},
    "aznews tv": {"name": "Aznews TV", "group": "Xeber", "tvg_id": "AznewsTV.az", "matches": ["aznews tv", "aznews"]},
    # Azerbaycan Idman
    "cbc sport": {"name": "CBC Sport", "group": "Idman", "tvg_id": "CBCSport.az", "matches": ["cbc sport", "cbcsport"]},
    "idman az": {"name": "İdman Azərbaycan", "group": "Idman", "tvg_id": "IdmanAzerbaijan.az", "matches": ["idman az", "idman azerbaycan", "idmanazerbaijan", "idman tv"]},
    # Turkiye - Esas
    "star tv": {"name": "Star TV", "group": "Turkiye - Esas", "tvg_id": "StarTV.tr", "matches": ["star tv", "startv", "star hd"]},
    "show tv": {"name": "Show TV", "group": "Turkiye - Esas", "tvg_id": "ShowTV.tr", "matches": ["show tv", "showtv", "show hd"]},
    "atv tr": {"name": "ATV", "group": "Turkiye - Esas", "tvg_id": "ATV.tr", "matches": ["atv turkiye", "tr: atv", "atv hd", "atv tr", "atv"]},
    "kanal d": {"name": "Kanal D", "group": "Turkiye - Esas", "tvg_id": "KanalD.tr", "matches": ["kanal d", "kanald"]},
    "now tv": {"name": "NOW TV", "group": "Turkiye - Esas", "tvg_id": "NowTV.tr", "matches": ["now tv", "nowtv", "fox tv", "fox hd", "now tr"]},
    "tv8": {"name": "TV8", "group": "Turkiye - Esas", "tvg_id": "TV8.tr", "matches": ["tv8", "tv8 hd"]},
    "trt 1": {"name": "TRT 1", "group": "Turkiye - Esas", "tvg_id": "TRT1.tr", "matches": ["trt 1", "trt1", "trt 1 hd"]},
    "trt 2": {"name": "TRT 2", "group": "Turkiye - Esas", "tvg_id": "TRT2.tr", "matches": ["trt 2", "trt2"]},
    "trt avaz": {"name": "TRT Avaz", "group": "Turkiye - Esas", "tvg_id": "TRTAvaz.tr", "matches": ["trt avaz", "trtavaz"]},
    "trt turk": {"name": "TRT Türk", "group": "Turkiye - Esas", "tvg_id": "TRTTurk.tr", "matches": ["trt turk", "trtturk"]},
    "teve2": {"name": "Teve2", "group": "Turkiye - Esas", "tvg_id": "Teve2.tr", "matches": ["teve2", "teve 2"]},
    "kanal 7": {"name": "Kanal 7", "group": "Turkiye - Esas", "tvg_id": "Kanal7.tr", "matches": ["kanal 7", "kanal7"]},
    "beyaz tv": {"name": "Beyaz TV", "group": "Turkiye - Esas", "tvg_id": "BeyazTV.tr", "matches": ["beyaz tv", "beyaztv"]},
    "euro star": {"name": "Euro Star (Star Avrupa)", "group": "Turkiye - Esas", "tvg_id": "EuroStar.tr", "matches": ["euro star", "eurostar", "star avrupa", "star tv europa"]},
    "show turk": {"name": "Show Türk", "group": "Turkiye - Esas", "tvg_id": "ShowTurk.tr", "matches": ["show turk", "showturk", "show avrupa", "show tv europa"]},
    "atv avrupa": {"name": "ATV Avrupa", "group": "Turkiye - Esas", "tvg_id": "ATVAvrupa.tr", "matches": ["atv avrupa", "atv europa"]},
    "euro d": {"name": "Euro D", "group": "Turkiye - Esas", "tvg_id": "EuroD.tr", "matches": ["euro d", "eurod", "kanal d avrupa"]},
    "tv8 int": {"name": "TV8 Int / Avrupa", "group": "Turkiye - Esas", "tvg_id": "TV8Int.tr", "matches": ["tv8 int", "tv8 avrupa", "tv8 international"]},
    # Turkiye - Haber / Idman
    "trt haber": {"name": "TRT Haber", "group": "Xeber", "tvg_id": "TRTHaber.tr", "matches": ["trt haber", "trthaber"]},
    "trt spor": {"name": "TRT Spor", "group": "Idman", "tvg_id": "TRTSpor.tr", "matches": ["trt spor", "trtspor", "trt spor yildiz"]},
    "tv8.5": {"name": "TV8.5", "group": "Idman", "tvg_id": "TV85.tr", "matches": ["tv8.5", "tv85", "tv 8.5"]},
    "a haber": {"name": "A Haber", "group": "Xeber", "tvg_id": "AHaber.tr", "matches": ["a haber", "ahaber"]},
    "cnnturk": {"name": "CNN Türk", "group": "Xeber", "tvg_id": "CNNTurk.tr", "matches": ["cnn turk", "cnnturk"]},
    "haberturk": {"name": "Habertürk", "group": "Xeber", "tvg_id": "Haberturk.tr", "matches": ["haberturk"]},
    "ntv": {"name": "NTV", "group": "Xeber", "tvg_id": "NTV.tr", "matches": ["ntv tr", "ntv turkiye", "ntv"]},
    "sozcu tv": {"name": "Sözcü TV", "group": "Xeber", "tvg_id": "SozcuTV.tr", "matches": ["sozcu tv", "szc tv"]},
    "halk tv": {"name": "Halk TV", "group": "Xeber", "tvg_id": "HalkTV.tr", "matches": ["halk tv", "halktv"]},
    "bloomberg ht": {"name": "Bloomberg HT", "group": "Xeber", "tvg_id": "BloombergHT.tr", "matches": ["bloomberg ht"]},
    "tbmm tv": {"name": "TBMM TV", "group": "Xeber", "tvg_id": "TBMMTV.tr", "matches": ["tbmm tv"]},
    "benguturk tv": {"name": "Bengütürk TV", "group": "Xeber", "tvg_id": "BenguturkTV.tr", "matches": ["benguturk tv", "benguturk"]},
}

BLOCKED_PAY_KEYWORDS = [
    "bein sports", "s sport", "exxen", "tivibu", "smart spor", "d-smart",
]

EXCLUDED_KEYWORDS = [
    "russia", "ru:", "ukraine", "ua:", "bulgaria", "poland",
    "iran", "persian", "farsi", ".ir/", "fx russia", "fox kids",
    "catcast.tv", "indiyskoye kino", "kinomix",
]

CYRILLIC_PATTERN = re.compile(r"[\u0400-\u04FF]")

DEFAULT_SOURCES = [
    "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/az.m3u",
    "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/tr.m3u",
]

ATTR_PATTERN = re.compile(r'([a-zA-Z0-9_-]+)="([^"]*)"')
EXTINF_ENTRY_PATTERN = re.compile(r'(#EXTINF:[^\r\n]+)\r?\n(https?://[^\s\r\n]+)')
RES_TAG_PATTERN = re.compile(r'\(\d+p\)|\b\d{3,4}x\d{3,4}\b', re.IGNORECASE)
STATUS_TAG_PATTERN = re.compile(r'\[(geo-blocked|not 24/7)\]', re.IGNORECASE)


def normalize_text(text: str) -> str:
    """Türkçe ve Azerbaycanca karakterleri güvenli biçimde normalize eder.

    Özellikle Python'da 'İ'.lower() -> 'i\\u0307' (birleştirici noktalı) dönüşümünü
    önler ve 'ə'/'Ə' gibi NFKD ile ayrışmayan harfleri eşleştirme için sadeleştirir.
    """
    if not text:
        return ""
    text = (
        text.replace("İ", "i")
        .replace("I", "i")
        .replace("ı", "i")
        .replace("Ə", "e")
        .replace("ə", "e")
    )
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", text).strip().lower()


def canonical_url(url: str) -> str:
    """Çift yayın tespiti için şema ve gereksiz eğik çizgiyi normalize eder."""
    parsed = urlparse(url.strip())
    host = parsed.netloc.lower()
    path = parsed.path.rstrip("/").lower()
    return f"{host}{path}"


def extract_extinf_fields(extinf_line: str) -> tuple[dict[str, str], str]:
    """#EXTINF satırından tırnak içindeki attribute'ları ve kanal adını güvenle ayırır."""
    attrs: dict[str, str] = {}
    for key, value in ATTR_PATTERN.findall(extinf_line):
        attrs[key.lower()] = value.strip()

    # Tırnak dışındaki son virgülü bul (logo/title içinde virgül varsa kırılmasın)
    in_quotes = False
    last_comma = -1
    for i, ch in enumerate(extinf_line):
        if ch == '"':
            in_quotes = not in_quotes
        elif ch == "," and not in_quotes:
            last_comma = i

    name = extinf_line[last_comma + 1 :].strip() if last_comma != -1 else extinf_line.rsplit(",", 1)[-1].strip()
    return attrs, name


def format_extinf(name: str, group: str, tvg_id: str = "", tvg_logo: str = "") -> str:
    parts = ["#EXTINF:-1"]
    if tvg_id:
        parts.append(f'tvg-id="{tvg_id}"')
    if tvg_logo:
        parts.append(f'tvg-logo="{tvg_logo}"')
    parts.append(f'tvg-group="{group}"')
    parts.append(f'group-title="{group}"')
    return " ".join(parts) + f",{name}"


def load_sources(sources_file: str = "sources.txt") -> list[str]:
    sources: list[str] = []
    if os.path.exists(sources_file):
        with open(sources_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and line not in sources:
                    sources.append(line)
    return sources or list(DEFAULT_SOURCES)


def fetch_source_content(source_url: str, timeout: int = 12) -> tuple[str, str]:
    try:
        req = urllib.request.Request(source_url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return source_url, response.read().decode("utf-8", errors="ignore")
    except Exception as exc:
        print(f"Kaynak okunamadı ({source_url}): {exc}")
        return source_url, ""


def classify_channel(channel_name: str, raw_group: str, stream_url: str):
    name_norm = normalize_text(channel_name)
    # "ATV Alanya" veya "ATV Avrupa" gibi bölgesel kanalları ana ATV ile karıştırmamak için
    clean_name_norm = re.sub(r"\s*\([^)]*\)|\s*\[[^\]]*\]", "", name_norm).strip()
    clean_name_norm = re.sub(r"^(tr|az)\s*:\s*", "", clean_name_norm).strip()
    group_norm = normalize_text(raw_group)
    url_lower = stream_url.lower().strip()

    if any(b in name_norm for b in BLOCKED_PAY_KEYWORDS):
        return None

    if any(ex in name_norm or ex in url_lower for ex in EXCLUDED_KEYWORDS):
        return None

    if CYRILLIC_PATTERN.search(channel_name):
        return None

    # 'CBC' yabancı haber kanalıyla (Canadian) çakışmasın; sadece URL/isim AZ ise alalım
    # Önce özel (daha uzun) eşleşmeler kontrol edilsin
    for key, data in MASTER_CHANNELS.items():
        if key == "cbc" and "azerbaycan" not in group_norm and "azerbaijan" not in group_norm and not any(
            k in url_lower for k in [".az", "185.118.50.218/cbc", "cbc.az"]
        ):
            continue
        if key == "atv tr" and clean_name_norm not in {"atv", "atv turkiye", "atv hd", "atv tr"}:
            continue
        if key == "ntv" and clean_name_norm not in {"ntv", "ntv tr", "ntv turkiye", "ntv hd"}:
            continue

        for match in data["matches"]:
            pattern = r"(^|\b)" + re.escape(match) + r"(\b|$)"
            if re.search(pattern, name_norm):
                if match in {"now tv", "nowtv", "fox tv", "fox"} and re.search(r"\b(ru|us|usa|uk|ir)\b", name_norm):
                    continue
                return data["group"], data["name"], data["tvg_id"], True

    if any(k in group_norm or k in name_norm for k in ["idman", "sport", "futbol"]):
        return "Idman", channel_name, "", False

    if any(k in group_norm or k in name_norm for k in ["xeber", "haber", "news"]):
        return "Xeber", channel_name, "", False

    if any(
        k in group_norm or k in name_norm
        for k in ["usaq", "cocuk", "kids", "senedli", "belgesel", "documentary", "cartoon network", "zarok", "trt eba"]
    ):
        return "Usaq ve Senedli", channel_name, "", False

    if any(
        k in group_norm or k in name_norm
        for k in ["kino", "cinema", "sinema", "movie", "cine 1", "cine 5", "cine+"]
    ):
        return "Kino ve Eylence", channel_name, "", False

    if any(
        k in group_norm or k in name_norm
        for k in ["musiqi", "music", "muzik", "radyo", "radio", "powerturk", "power tv"]
    ):
        return "Musiqi", channel_name, "", False

    if "azerbaycan" in group_norm or "azerbaijan" in group_norm or re.search(r"\baz\b", group_norm):
        return "Azerbaycan", channel_name, "", False

    if "turkiye" in group_norm or "turkey" in group_norm or re.search(r"\btr\b", group_norm):
        return "Turkiye - Esas", channel_name, "", False

    return "Digər Kanallar", channel_name, "", False


def pick_better_entry(existing: dict, candidate: dict) -> dict:
    """Aynı canonical URL için daha kaliteli kaydı seçer ve eksik logo/id bilgisini birleştirir."""
    def score(item: dict) -> tuple:
        return (
            1 if item["is_master"] else 0,
            0 if STATUS_TAG_PATTERN.search(item["raw_name"]) else 1,
            1 if item["url"].startswith("https://") else 0,
            1 if RES_TAG_PATTERN.search(item["raw_name"]) else 0,
            1 if item["tvg_logo"] else 0,
            1 if item["tvg_id"] else 0,
        )

    winner, loser = (candidate, existing) if score(candidate) > score(existing) else (existing, candidate)
    merged = dict(winner)
    if not merged["tvg_logo"] and loser["tvg_logo"]:
        merged["tvg_logo"] = loser["tvg_logo"]
    if not merged["tvg_id"] and loser["tvg_id"]:
        merged["tvg_id"] = loser["tvg_id"]
    return merged


def sort_key(item: dict) -> tuple:
    group_idx = GROUP_ORDER.index(item["group"]) if item["group"] in GROUP_ORDER else len(GROUP_ORDER)
    return (
        group_idx,
        0 if item["is_master"] else 1,
        normalize_text(item["name"]),
        0 if item["url"].startswith("https://") else 1,
        item["url"],
    )


def write_playlist_atomic(output_path: str, items: list[dict]) -> None:
    tmp_path = f"{output_path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        f.write("#EXTM3U\n")
        for item in items:
            f.write(format_extinf(item["name"], item["group"], item["tvg_id"], item["tvg_logo"]) + "\n")
            f.write(item["url"] + "\n")
    os.replace(tmp_path, output_path)


def build_playlist(sources_file: str = "sources.txt", output_path: str = "playlist_all.m3u") -> int:
    sources = load_sources(sources_file)
    print(f"Aktif kaynak sayısı: {len(sources)}")

    with ThreadPoolExecutor(max_workers=min(8, max(1, len(sources)))) as executor:
        results = list(executor.map(fetch_source_content, sources))

    raw_entries: list[tuple[str, str]] = []
    for url, content in results:
        if not content:
            continue
        found = EXTINF_ENTRY_PATTERN.findall(content)
        print(f"  - {url}: {len(found)} ham kanal")
        raw_entries.extend(found)

    print(f"Toplam {len(raw_entries)} ham kanal işleniyor...")

    if not raw_entries:
        print("Hiç kanal alınamadı; mevcut çıktı dosyası korunuyor.")
        return 0

    deduped: dict[str, dict] = {}
    duplicate_count = 0
    filtered_count = 0

    for extinf_line, stream_url in raw_entries:
        stream_url = stream_url.strip()
        attrs, raw_name = extract_extinf_fields(extinf_line)
        raw_group = attrs.get("group-title", "") or attrs.get("tvg-group", "")

        classification = classify_channel(raw_name, raw_group, stream_url)
        if not classification:
            filtered_count += 1
            continue

        group, name, master_tvg_id, is_master = classification
        tvg_id = master_tvg_id or attrs.get("tvg-id", "")
        tvg_logo = attrs.get("tvg-logo", "")

        entry = {
            "name": name,
            "raw_name": raw_name,
            "group": group,
            "tvg_id": tvg_id,
            "tvg_logo": tvg_logo,
            "url": stream_url,
            "is_master": is_master,
        }

        url_key = canonical_url(stream_url)
        if url_key in deduped:
            duplicate_count += 1
            deduped[url_key] = pick_better_entry(deduped[url_key], entry)
        else:
            deduped[url_key] = entry

    # Aynı tvg-id'ye sahip yedek yayınlara da mevcut logoyu aktar
    logo_by_id: dict[str, str] = {}
    for item in deduped.values():
        if item["tvg_id"] and item["tvg_logo"] and item["tvg_id"] not in logo_by_id:
            logo_by_id[item["tvg_id"]] = item["tvg_logo"]
    for item in deduped.values():
        if item["tvg_id"] and not item["tvg_logo"] and item["tvg_id"] in logo_by_id:
            item["tvg_logo"] = logo_by_id[item["tvg_id"]]

    final_items = sorted(deduped.values(), key=sort_key)
    write_playlist_atomic(output_path, final_items)

    print(
        f"Tamamlandı! Yazılan: {len(final_items)} tekil kanal | "
        f"Temizlenen çift URL: {duplicate_count} | Filtrelenen: {filtered_count}"
    )
    print(f"Çıktı dosyası: {output_path}")
    return len(final_items)


def main():
    parser = argparse.ArgumentParser(description="AZ/TR IPTV playlist toplayıcı ve temizleyici")
    parser.add_argument("--sources", default="sources.txt", help="Kaynak M3U URL listesi")
    parser.add_argument("--output", default="playlist_all.m3u", help="Temizlenmiş çıktı M3U dosyası")
    args = parser.parse_args()
    build_playlist(args.sources, args.output)


if __name__ == "__main__":
    main()
