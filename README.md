# iptv-playlist-pro

Azerbaycan ve Türkiye odaklı, otomatik güncellenen, **çift URL'lerden temizlenmiş**, **Unicode eşleşmesi düzeltilmiş** ve **`ffprobe` ile çalışan yayınları doğrulayan** IPTV oynatma listesi.

## Oynatma Listesi Linkleri

IPTV oynatıcında doğrudan şu adresleri kullanabilirsin:

- **Doğrulanmış çalışan kanallar (önerilen):**
  `https://raw.githubusercontent.com/kmilturan/iptv-playlist-pro/main/playlist.m3u`
- **Tüm temizlenmiş / tekilleştirilmiş kanallar (coğrafi kısıtlı olabilecek kanallar dahil):**
  `https://raw.githubusercontent.com/kmilturan/iptv-playlist-pro/main/playlist_all.m3u`
- **Son doğrulama raporu:**
  `https://raw.githubusercontent.com/kmilturan/iptv-playlist-pro/main/validation_report.json`

## Neler İyileştirildi?

- **Duplicate URL temizliği:** `http`/`https` farkı ve sondaki `/` normalize edilerek aynı akışa işaret eden çift kayıtlar tekilleştirilir; `https://` ve `MASTER_CHANNELS` kayıtları önceliklendirilir.
- **Türkçe/Azerbaycanca Unicode düzeltmesi:** `İ`, `I`, `ı`, `Ə`, `ə` ve aksanlı karakterler güvenli şekilde normalize edilerek `İctimai TV` gibi kanalların öncelikli listeyi kaçırması önlenir.
- **Logo ve metadata koruma:** Kaynak M3U'lardaki `tvg-logo` ve `tvg-id` bilgileri korunur ve birleştirilir.
- **Gelişmiş `iptv_validator.py`:**
  - Önce hızlı HTTP/M3U8 kontrolü, ardından `ffprobe` ile gerçek video akışı doğrulaması (paralel `ThreadPoolExecutor`).
  - HTTP `403`/`451` (coğrafi kısıt olası) yayınları kırık linklerden ayrı raporlar.
  - Çözünürlük ekleme hatası (`"x" not in clean_extinf`) düzeltildi; artık sadece kanal adına regex ile eklenir.
  - Güvenlik eşiği (`--min-working`) ve atomik yazma ile ağ kesintisinde mevcut `playlist.m3u` silinmez.
- **Güvenli GitHub Actions:** `git push --force` kaldırıldı, `concurrency` ve `timeout-minutes` eklendi, 3 saatte bir otomatik güncellenip doğrulanır.

## Yerel Kullanım

```bash
# 1. Kaynakları çek, temizle ve tekilleştir
python3 update_playlist.py --sources sources.txt --output playlist_all.m3u

# 2. Çalışan kanalları doğrula (ffprobe kuruluysa otomatik kullanılır)
python3 iptv_validator.py --input playlist_all.m3u --output playlist.m3u

# İsteğe bağlı: Coğrafi kısıtlı (HTTP 403/451) kanalları da korumak için
python3 iptv_validator.py --input playlist_all.m3u --output playlist.m3u --include-geoblocked
```
