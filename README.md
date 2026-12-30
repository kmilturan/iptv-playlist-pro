# iptv-playlist-pro

Azerbaycan ve Türkiye odaklı, otomatik güncellenen, **çift URL'lerden temizlenmiş** ve **`ffprobe` ile doğrulanıp kırık linkleri silen** IPTV oynatma listesi.

## Oynatma Listesi Linkleri

IPTV oynatıcında doğrudan şu adresi kullanabilirsin:

- **Çalışan kanallar (`playlist.m3u` — geo-blocked AZ/TR kanalları varsayılan olarak korunur, kırık linkler silinir):**
  `https://raw.githubusercontent.com/kmilturan/iptv-playlist-pro/main/playlist.m3u`
- **Son doğrulama raporu (`validation_report.json`):**
  `https://raw.githubusercontent.com/kmilturan/iptv-playlist-pro/main/validation_report.json`

## Nasıl Çalışır?

1. `update_playlist.py` kaynaklardaki (`sources.txt`) yayınları toplar, Türkçe/Azerbaycanca Unicode normalizasyonu (`İ`, `I`, `ı`, `Ə`, `ə`) ile sınıflandırır, `tvg-logo`/`tvg-id` bilgilerini korur, yabancı/Kiril/pay-TV/`catcast.tv` akışlarını eler ve çift URL'leri temizleyip geçici `candidates.m3u` dosyasına yazar.
2. `iptv_validator.py` önce hızlı HTTP/M3U8 ön kontrolü, ardından paralel `ffprobe` doğrulaması yapar:
   - **Çalışan** kanalları gerçek çözünürlük etiketiyle korur.
   - **HTTP 403/451 (muhtemel geo-blocked)** kanalları GitHub Actions'ta varsayılan olarak (`include_geoblocked: true`) korur ki Azerbaycan/Türkiye'den izlenen kanallar yanlışlıkla silinmesin; raporda ayrı listeler.
   - **Kırık / erişilemeyen** kanalları tamamen siler ve depoda sadece temiz `playlist.m3u` saklanır.
3. GitHub Actions (`autoupdate.yml`) bu işlemi **3 saatte bir** otomatik çalıştırır ve sadece değişiklik varsa güvenli `git push` (`--force` olmadan) yapar.

## Yerel Kullanım

```bash
# 1. Geçici aday listeyi oluştur
python3 update_playlist.py --sources sources.txt --output candidates.m3u

# 2. Çalışan (+ geo-blocked) kanalları koru, kırıkları sil
python3 iptv_validator.py --input candidates.m3u --output playlist.m3u --include-geoblocked
rm -f candidates.m3u

# Sadece runner IP'sinden açılan kanalları tutmak için --include-geoblocked bayrağını kaldır:
python3 iptv_validator.py --input candidates.m3u --output playlist.m3u
```
