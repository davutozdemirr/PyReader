# Geliştirme ve paylaşım

[Kurulum](README.md#kurulum) · [Gizlilik](PRIVACY.md) · [Güvenlik bildirimi](SECURITY.md)

## Proje düzeni

| Dosya | Görev |
| --- | --- |
| [PyReader.py](client/PyReader.py) | Windows süreç taraması, ana görünüm, eylemler ve dışa aktarma |
| [fleet.py](client/fleet.py) | Profiller, başlatma kontrolü, konsol, zamanlama ve kurtarma |
| [telemetry.py](client/telemetry.py) | Süreç ağacında kaynak dağıtımı ve SQLite geçmişi |
| [hub.py](client/hub.py) | Bot merkezi, ayarlar ve grafikler |
| [tray.py](client/tray.py) | Windows bildirim alanı |
| [player.c](native/player.c) | Windows zamanlayıcısı, sıkıştırılmış kareler ve GDI çizimi |
| [playback.py](client/playback.py) | Windows oynatıcısının Python bağlantısı |
| [motion.py](client/motion.py) | Görünüm boyutları, etkileşim ve yedek çizim |
| [benchmark.py](tools/benchmark.py) | Yalıtılmış profille yerel çizim ölçümü |

## Değişiklikleri sınama

Proje kökünde kurulumdan sonra çalıştırın.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Önce `compile_player.py` çalıştırılırsa testler 1.530 karenin tamamını Python LZ4 çıktısıyla bayt düzeyinde karşılaştırır. Derlenmiş kitaplık bulunmadığında yalnızca ilgili testler atlanır. `client/pyreader_frames.dll` dosyasını yerel olarak üretin ve depoya eklemeyin.

Testler geçici klasörlerde örnek betikler oluşturur. Canlı bir bot üzerinde deneme yapmanız gerekmez. Arayüz değişikliğinde [örnek botu](examples/pulse_demo.py) kullanarak şu akışları kontrol edin.

- Aynı betiği ikinci kez başlatma girişimi engellenmeli.
- Başarı zamanı ilerlemeli. Normal bitiş kurtarmayı tetiklememeli.
- Dar pencerede ana düğmeler erişilebilir kalmalı. Tepsiden dönüldüğünde liste güncellenmeli.
- Bir süreç seçildikten sonra ağ sekmesine geçildiğinde liste yenilenmeye devam etmeli.
- Konsol veya komut satırındaki özel bir değer CSV ve JSON dosyalarına taşınmamalı.

## İlk paylaşım kontrolü

1. Yalnızca proje kökünü kullanın. Çalışma dosyaları, canlı kayıtlar, kurulum arşivleri ve derlenmiş EXE depo dışında kalmalıdır.
2. Temiz klasörde, sanal ortamı oluşturmadan önce `py -3.14 tools\check_release.py` çalıştırın. Bu kip klasördeki fazladan dosyaları da reddeder.
3. Bir Git deposu başlattıktan sonra aşağıdaki komutlar ile eklenecek dosyaları yerelde inceleyin. `git add` dosyaları yerel hazırlama alanına alır.

```powershell
git status --short
git add -- .
git diff --cached --stat
git diff --cached
py -3.14 tools\check_release.py --index
```

4. İlk commit öncesinde `git var GIT_AUTHOR_IDENT` ve `git var GIT_COMMITTER_IDENT` çıktılarını yalnızca kendi ekranınızda kontrol edin. Görünmesini istemediğiniz kişisel e-posta adresi yerine hesabınızın gizli e-posta seçeneğini kullanın. Yazar adını da kontrol edin.
5. Yeni bir dosya gerekiyorsa içeriğini inceleyin. `.gitignore` ve [denetim betiğinin](tools/check_release.py) dosya listesini birlikte güncelleyin. Görsel değişikliklerinde yeni dosyayı açıp kontrol ettikten sonra özetini güncelleyin.

Denetim, onaylanmış dosya adlarına, belirli metin kalıplarına ve görsel dosyaların SHA-256 özetlerine bakar. `--index` seçeneği Git'in hazırlama alanındaki sürümleri kontrol eder. Geçmiş commit'ler, görsel içeriğindeki yazılar, her olası gizli bilgi ve yazar kimliği bu kontrolün kapsamı dışındadır.
