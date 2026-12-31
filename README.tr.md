<p align="center">
  <img src="docs/media/tr/pyreader.gif" width="1120" alt="PyReader 4.2. Mavi platform üzerinde süzülen 3B robot el sallıyor.">
</p>

<p align="center">
  <a href="README.md">English</a> &nbsp; · &nbsp;
  <a href="#kurulum">Kurulum</a> &nbsp; · &nbsp;
  <a href="#ilk-bot">İlk bot</a> &nbsp; · &nbsp;
  <a href="#bot-merkezi">Bot merkezi</a> &nbsp; · &nbsp;
  <a href="PRIVACY.md">Gizlilik</a> &nbsp; · &nbsp;
  <a href="CONTRIBUTING.md">Katkı</a>
</p>

# PyReader

[Code signing policy](SIGNING.md)

**Windows için yerel Python süreç ve bot yöneticisi.** Bir botun ne kadar bellek kullandığını görmek için Python, Node ve tarayıcı süreçlerini tek tek toplamanız gerekmez. PyReader ilişkili süreçleri aynı satırda toplar. Botun son başarılı işlemini, hatalarını ve kaynak geçmişini bir profilden takip edebilirsiniz.

![PyReader ana ekranında CPU, RAM, süreçler ve gruplar](docs/media/tr/dashboard.png)

*Görsellerdeki botlar, adlar ve ölçümler örnektir. Tüm görseller bu depodan yüklenir.*

## Kurulum

**[Windows x64 için indir](https://github.com/davutozdemirr/PyReader/releases/latest)** · **[Microsoft Store'dan al](https://apps.microsoft.com/detail/9P8BHX8G1ST7)** · Kurulum için `PyReader-Setup-4.2.1-x64.exe`, doğrudan çalıştırmak için `PyReader.exe` dosyasını seçin. Dosyalar dijital imza içermez. SHA-256 özetleri aynı sürüm sayfasındadır.

İlk kurulumda Türkçe seçebilirsiniz. Üst çubuktaki dil menüsünden de **Türkçe** veya **English** seçip uygulamayı tamamen kapatarak yeniden açabilirsiniz. Profilleriniz, grup adlarınız ve botların kendi çıktıları olduğu gibi kalır. Sistem iletişim kutuları Windows dilini kullanabilir.

### Kaynaktan çalıştırma

Windows x64 üzerinde Python 3.14.5 ile test edildi. Hızlandırılmış oynatıcı için derleme sırasında Zig kullanılır. Proje klasöründe PowerShell açın. Aşağıdaki komutlar bağımlılıkları projeye özel bir sanal ortama kurar.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe compile_player.py
.\.venv\Scripts\python.exe client\PyReader.py
```

Kurulum betiği, `frames` klasöründeki on parçayı birleştirir ve SHA-256 özetini doğrular. Bu işlem internet bağlantısı gerektirmez. Kendi ürettiğiniz kareleri korumak için mevcut bir model arşivi değiştirilmez.

Yalnızca Python ile çalıştırmak için `requirements.txt` dosyasını kullanıp `compile_player.py` yerine `.\.venv\Scripts\python.exe prepare_assets.py` çalıştırın. Bu durumda uygulama yedek oynatıcıya geçer.

### Tek dosyalık Windows uygulaması

EXE için Python 3.14.5 x64 ve Tcl/Tk 8.6 kullanın.

```powershell
.\.venv\Scripts\python.exe build.py
```

Çıktı `dist\PyReader.exe` olur. Derlenmiş uygulama kendi arayüzü için Python içerir. Botları çalıştırmak için ayrıca bir Python yorumlayıcısı ve ilgili botun bağımlılıkları gerekir. Botun kendi sanal ortamını profilinden seçebilirsiniz.

## İlk bot

1. **Bot merkezi → Yeni profil** yolunu izleyin.
2. **Python betiği** alanında [pulse_demo.py](examples/pulse_demo.py) dosyasını seçin. Grup adına `Deneme` yazın.
3. **Sinyal süresi** alanına `10` girin. Otomatik yeniden başlatmayı kapalı, saat alanlarını boş bırakın.
4. **Kaydet → Başlat** düğmelerini kullanın ve **Konsol** sekmesini açın.

Örnek bot iki saniyede bir hesap yapar. Her başarılı adımda **Son başarı** zamanı yenilenir. On adım sonunda bot kendiliğinden kapanır ve **Tamamlandı** görünür. Örnek ağ bağlantısı veya hesap gerektirmez.

> [!TIP]
> Çalışan bir betiğe sağ tıklayıp **Bot merkezinde aç** seçeneğini kullanarak profil alanlarını doldurabilirsiniz. Harici süreç o anki yöneticisinin kontrolünde kalır.

## Bot merkezi

| İhtiyaç | Nasıl çalışır? |
| --- | --- |
| Kaynak tüketimini görmek | **CPU +** ve **RAM +** sütunları, Python sürecini ve ona bağlanan alt süreçleri içerir. Başlığa tıklayarak sıralayın. |
| Botları ayırmak | Proje grubu oluşturun ve ana ekrandaki grup filtresini kullanın. Profilsiz betiklerde klasör adı kullanılır. |
| Çift başlatmayı önlemek | Başlatmadan hemen önce betiğin tam yolu çalışan ve yeni başlatılmış süreçlerle karşılaştırılır. Erişilemeyen komutlar tespit edilemeyebilir. |
| CPU ve RAM uyarısı almak | İki ardışık ölçümde sınır aşılırsa uyarı gelir. `0` ilgili sınırı kapatır. Kaynak uyarısı botu durdurmaz. |
| Hataları incelemek | Merkezden başlatılan her bot için son 300 satır bellekte tutulur. Çıktıyı dondurun veya yalnızca hataları gösterin. |
| Sorunlu botu bulmak | Başarı sinyali gecikmesi, hatalı çıkış ve normal tamamlanma ayrı gösterilir. |
| Kurtarmayı sınırlamak | İsteğe bağlı kurtarma, hatalı çıkışta 5, 15 ve 45 saniye bekler. On dakikada en çok üç deneme yapar. |
| Saat belirlemek | Başlangıç ve bitiş saatleri günlük, yerel saatle çalışır. PyReader kapalıyken kaçırılan saatler sonradan uygulanmaz. |
| Arka planda izlemek | **Tepsiye al** çizimi durdurur. Zamanlama ve etkin izleme devam eder. Tepsi simgesine tıklayarak geri dönün. |
| Eğilimi görmek | **Geçmiş** sekmesinde son 1, 6 veya 24 saati karşılaştırın. Tarama yapıldığında her dakika için bir örnek kaydedilir. |

<p align="center">
  <a href="docs/media/tr/profile.png"><img src="docs/media/tr/profile.png" width="49%" alt="Profilde kaynak sınırları ve günlük zamanlama"></a>
  <a href="docs/media/tr/history.png"><img src="docs/media/tr/history.png" width="49%" alt="Botun son bir saatlik CPU ve RAM grafikleri"></a>
</p>

### Başarı sinyali

Bir işlemin açık kalması, işini tamamladığını göstermez. Kendi botunuzda her başarılı çevrimin **sonunda**, tek satır halinde şu sinyali gönderin.

```python
print("PYREADER_OK", flush=True)
```

Bunun yerine **Son başarılı işlemi gösteren dosya** alanından her başarıda güncellenen bir dosya seçebilirsiniz. PyReader yalnızca değişiklik zamanını okur. Zaman aşımını en uzun normal çevrimden daha yüksek ayarlayın. İlk sinyal hiç gelmezse uyarı verilir. Yanıtsızlık nedeniyle yeniden başlatma için en az bir başarılı sinyal ve iki kurtarma seçeneğinin de açık olması gerekir.

> [!IMPORTANT]
> Botu başka bir uygulama yönetiyorsa zamanlamayı ve otomatik kurtarmayı kapalı bırakın. PyReader yalnızca bu oturumda **Bot merkezi** üzerinden başlattığı süreçlere otomatik müdahale eder. Ana listedeki elle sonlandırma komutları harici süreçlere de uygulanabilir.

### Ölçümleri yorumlama

- Her alt süreç, listelenen en yakın Python üst sürecine bir kez yazılır. İç içe çalışan Python betikleri kendi satırlarında kalır. CPU payı tüm mantıksal işlemciler üzerinden hesaplanır.
- PyReader uygun sistemlerde [Windows özel çalışma kümesini](https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-process_memory_counters_ex2) kullanır. `~` işareti, RSS kullanıldığını veya bazı süreçlerin okunamadığını belirtir. Ayrıntılardaki **RAM (RSS)** yalnızca seçili sürece aittir.
- **Otomatik** kapalıyken liste, sınır kontrolleri ve geçmiş yeni taramayı bekler. Profilin zamanlayıcısı ve yönetilen sürecin çıkış kontrolü ayrı çalışır. **Son ölçüm** en son tarama zamanını gösterir.
- **Alt süreçler ve ağ** ayrıntıları ayrı bir iş parçacığında sorgulanır. Yük arttığında sorgu aralığı uzar.

## 3B animasyonlar

Robot ve kart simgelerinin geometrisi [GLSL sahnesinde](model.frag) tanımlıdır. [Üretim betiği](render.py) kareleri önceden hesaplar. Uygulama, [oynatıcı](client/motion.py) üzerinden yalnızca ihtiyaç duyulan kareyi açar. Robotun üzerine tıkladığınızda el sallar.

**4.2 sürümünde** [Windows oynatıcısı](native/player.c) kare zamanlamasını, açma işlemini ve çizimi Python'dan bağımsız yürütür. Hedef **60 kare/sn**. Eski kareleri sıraya koymak yerine doğrudan geçerli zamana ait kareyi çizer. Pencere küçültüldüğünde veya tepsiye alındığında çizim durur. Python yedek oynatıcısı gerektiğinde 30 kare/sn hedefine iner.

Uygulama, pencere ve çizim iş parçacıklarına Windows'un normalin bir üstündeki önceliğini verir. Süreç tarayıcısı da yalnızca ölçüm sırasında bu önceliği kullanır. Botların işlem önceliği otomatik olarak değiştirilmez.

Kendi bilgisayarınızda `.\.venv\Scripts\python.exe tools\benchmark.py --seconds 30` komutuyla ölçebilirsiniz. Robotu görünür tutun. [Ölçüm aracı](tools/benchmark.py) başarılı çizimlerin hızını, kare sürelerini ve aynı anda en az %99 CPU ve RAM gözlenen örnekleri raporlar. Kendi başına yük oluşturmaz. Çizim hızı ekranın fiziksel yenileme hızından farklı olabilir. Sabit kare hızı garanti edilemez.

<details>
<summary>Modelleri ve README animasyonunu yeniden üretme</summary>

Hazır kareler depoda bulunur. Yeniden üretmek için OpenGL 3.3 destekleyen bir ortam gerekir. Aşağıdaki komutlar mevcut görselleri yeniler.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-render.txt
.\.venv\Scripts\python.exe render.py export
.\.venv\Scripts\python.exe tools\render_banner.py tr
```

Değişen görselleri paylaşmadan önce kontrol edin. Dağıtım denetimi beklediği dosya özetleri değişince durur.

</details>

## Gizlilik ve doğrulama

PyReader hesap açmayı gerektirmez. Ayarlar ve ölçümler yerel kullanıcı dizininde kalır. CSV ve JSON çıktıları komut satırını ve tam yolları içermez. Betik adları ve PID değerleri çıktıda kalır. Dosyaları paylaşmadan önce [gizlilik notunu](PRIVACY.md) okuyun.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Yayımlamadan önce [dosya denetimini](CONTRIBUTING.md) çalıştırın. Hassas bir sorun için [güvenlik bildirimini](SECURITY.md) izleyin. Üçüncü taraf LZ4 bildirimleri [lisans dosyasında](client/art/lz4-LICENSE) bulunur.

## Lisans

PyReader kodu ve özgün görselleri [MIT lisansı](LICENSE) kapsamındadır. Üçüncü taraf bileşenlerin kendi lisansları geçerlidir.
