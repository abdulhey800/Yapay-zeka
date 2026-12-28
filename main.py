import os
import math
import re
import json
import difflib
import urllib.request
import urllib.parse
from datetime import datetime
from gtts import gTTS

from kivy.core.window import Window
Window.softinput_mode = "below_target"

from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.uix.scrollview import ScrollView
from kivy.core.audio import SoundLoader
from kivy.clock import Clock

varsayilan_veri = [
    ["merhaba selam nasılsın", "Selam! Artık kendi Android uygulamamdayım. Hem hafızamı kullanıyorum hem de internetten araştırma yapabiliyorum!"],
    ["sen kimsin adın ne", "Ben senin telefonunda yaşayan, öğrendiklerini asla unutmayan ve internetten araştırma yapabilen hibrit yapay zeka asistanınım."],
    ["neler yapabilirsin", "Sohbet ederim, yeni bilgi öğrenirim, saat söylerim, hesap yaparım, not alırım ve araştır yazarsan Vikipedi'den bilgi getiririm."]
]

def kelimelere_ayir(metin):
    return re.findall(r'\w+', metin.lower())

def akilli_benzerlik(kullanici_sorusu, kayitli_soru):
    k1 = kelimelere_ayir(kullanici_sorusu)
    k2 = kelimelere_ayir(kayitli_soru)
    if not k1 or not k2:
        return 0
    harf_puani = difflib.SequenceMatcher(None, kullanici_sorusu.lower(), kayitli_soru.lower()).ratio()
    eslesen_kelime = 0
    for kelime1 in k1:
        en_iyi = max(difflib.SequenceMatcher(None, kelime1, kelime2).ratio() for kelime2 in k2)
        if en_iyi >= 0.70:
            eslesen_kelime += en_iyi
    kelime_puani = eslesen_kelime / max(len(k1), len(k2))
    return max(harf_puani, kelime_puani)

def internetten_arastir(konu):
    try:
        gereksizler = ["nedir", "kimdir", "kaç", "derece", "ne", "demek", "hakkında", "bilgi", "ver"]
        kelimeler = [k for k in konu.lower().split() if k not in gereksizler]
        aranacak = " ".join(kelimeler) if kelimeler else konu.strip()
        
        temiz_konu = urllib.parse.quote(aranacak)
        alan = "tr.wikipedia." + "org"
        
        arama_url = f"https://{alan}/w/api.php?action=query&list=search&srsearch={temiz_konu}&format=json&utf8=1"
        req = urllib.request.Request(arama_url, headers={"User-Agent": "YapayZekaAsistanim/1.0"})
        with urllib.request.urlopen(req, timeout=10) as yanit:
            veri = json.loads(yanit.read().decode("utf-8"))
            sonuclar = veri.get("query", {}).get("search", [])
            if not sonuclar:
                return None
            baslik = urllib.parse.quote(sonuclar[0]["title"].replace(" ", "_"))

        ozet_url = f"https://{alan}/api/rest_v1/page/summary/{baslik}"
        req2 = urllib.request.Request(ozet_url, headers={"User-Agent": "YapayZekaAsistanim/1.0"})
        with urllib.request.urlopen(req2, timeout=10) as yanit2:
            ozet_veri = json.loads(yanit2.read().decode("utf-8"))
            metin = ozet_veri.get("extract", "")
            if not metin:
                return None
            cumleler = metin.split(". ")
            kisa_ozet = ". ".join(cumleler[:2]) + "."
            return kisa_ozet
    except Exception:
        return None

class YapayZekaUygulamasi(App):
    def build(self):
        # APK içinde resmi Android uygulama veri klasörünü kullan
        ana_klasor = self.user_data_dir
        self.dosya_adi = os.path.join(ana_klasor, "yapay_zeka_beyni.json")
        self.not_dosyasi = os.path.join(ana_klasor, "asistan_notlari.txt")
        self.ses_dosyasi = os.path.join(ana_klasor, "asistan_ses.mp3")

        self.ses_aktif = True
        self.aktif_ses = None
        self.ogretme_asamasi = 0
        self.yeni_soru_taslak = ""

        if os.path.exists(self.dosya_adi):
            with open(self.dosya_adi, "r", encoding="utf-8") as f:
                self.egitim_verisi = json.load(f)
        else:
            self.egitim_verisi = [list(x) for x in varsayilan_veri]
            self.hafizayi_kaydet()

        ana_duzen = BoxLayout(orientation="vertical", padding=15, spacing=10)

        ust_bar = BoxLayout(size_hint_y=0.09, spacing=10)
        baslik = Label(text="Yapay Zeka Asistanım", font_size="19sp", bold=True)
        self.ses_buton = Button(text="Ses: AÇIK", size_hint_x=0.35, background_color=(0.2, 0.7, 0.3, 1))
        self.ses_buton.bind(on_press=self.ses_degistir)
        ust_bar.add_widget(baslik)
        ust_bar.add_widget(self.ses_buton)
        ana_duzen.add_widget(ust_bar)

        self.scroll = ScrollView(size_hint_y=0.69)
        self.sohbet_gecmisi = Label(
            text=f"[Sistem: {len(self.egitim_verisi)} yerel bilgi yüklendi]\n\nYapay Zeka: Merhaba! Genel kültür soruları için 'araştır güneş' yazabilir veya 'Yeni Bilgi Öğret' butonunu kullanabilirsin.\n",
            size_hint_y=None,
            font_size="17sp",
            halign="left",
            valign="top"
        )
        self.sohbet_gecmisi.bind(texture_size=self.sohbet_gecmisi.setter("size"))
        self.sohbet_gecmisi.bind(width=lambda *x: setattr(self.sohbet_gecmisi, "text_size", (self.scroll.width - 20, None)))
        self.scroll.add_widget(self.sohbet_gecmisi)
        ana_duzen.add_widget(self.scroll)

        alt_bar = BoxLayout(size_hint_y=0.22, orientation="vertical", spacing=8)
        self.girdi = TextInput(
            hint_text="Soru sor veya 'araştır güneş' yaz...",
            multiline=False,
            font_size="18sp",
            padding=[12, 12, 12, 12],
            background_color=(1, 1, 1, 1),
            foreground_color=(0, 0, 0, 1)
        )
        self.girdi.bind(on_text_validate=self.mesaj_gonder)

        buton_satiri = BoxLayout(spacing=8)
        gonder_btn = Button(text="Gönder", background_color=(0.1, 0.5, 0.9, 1), font_size="17sp", bold=True)
        gonder_btn.bind(on_press=self.mesaj_gonder)

        ogret_btn = Button(text="Yeni Bilgi Öğret", background_color=(0.9, 0.5, 0.1, 1), font_size="17sp", bold=True)
        ogret_btn.bind(on_press=self.ogret_baslat)

        buton_satiri.add_widget(gonder_btn)
        buton_satiri.add_widget(ogret_btn)

        alt_bar.add_widget(self.girdi)
        alt_bar.add_widget(buton_satiri)
        ana_duzen.add_widget(alt_bar)

        return ana_duzen

    def hafizayi_kaydet(self):
        with open(self.dosya_adi, "w", encoding="utf-8") as f:
            json.dump(self.egitim_verisi, f, ensure_ascii=False, indent=4)

    def ekrana_yaz(self, metin):
        self.sohbet_gecmisi.text += f"\n{metin}\n"
        Clock.schedule_once(lambda dt: setattr(self.scroll, "scroll_y", 0), 0.1)

    def ses_degistir(self, instance):
        self.ses_aktif = not self.ses_aktif
        if self.ses_aktif:
            self.ses_buton.text = "Ses: AÇIK"
            self.ses_buton.background_color = (0.2, 0.7, 0.3, 1)
            self.konus("Ses açıldı.")
        else:
            self.ses_buton.text = "Ses: KAPALI"
            self.ses_buton.background_color = (0.8, 0.2, 0.2, 1)

    def konus(self, metin):
        if not self.ses_aktif:
            return
        try:
            if self.aktif_ses:
                self.aktif_ses.stop()
                self.aktif_ses.unload()
            tts = gTTS(text=metin, lang="tr")
            tts.save(self.ses_dosyasi)
            self.aktif_ses = SoundLoader.load(self.ses_dosyasi)
            if self.aktif_ses:
                self.aktif_ses.play()
        except Exception:
            pass

    def ogret_baslat(self, instance):
        self.ogretme_asamasi = 1
        cevap = "Bana hangi soru sorulduğunda cevap vermemi istersin? Aşağıya yazıp Gönder'e bas."
        self.ekrana_yaz(f"Yapay Zeka: {cevap}")
        self.konus(cevap)

    def mesaj_gonder(self, instance):
        soru = self.girdi.text.strip()
        if not soru:
            return
        self.girdi.text = ""
        self.ekrana_yaz(f"Siz: {soru}")

        if self.ogretme_asamasi == 1:
            self.yeni_soru_taslak = soru
            self.ogretme_asamasi = 2
            cevap = f"Tamam, '{soru}' sorulduğunda ne cevap vereyim?"
            self.ekrana_yaz(f"Yapay Zeka: {cevap}")
            self.konus(cevap)
            return

        if self.ogretme_asamasi == 2:
            self.egitim_verisi = [item for item in self.egitim_verisi if akilli_benzerlik(self.yeni_soru_taslak, item[0]) < 0.45]
            self.egitim_verisi.insert(0, [self.yeni_soru_taslak, soru])
            self.hafizayi_kaydet()
            self.ogretme_asamasi = 0
            cevap = "Harika! Bu yeni bilgiyi kalıcı hafızama kaydettim."
            self.ekrana_yaz(f"Yapay Zeka: {cevap}")
            self.konus(cevap)
            return

        if soru.lower().startswith("araştır") or soru.lower().startswith("arastir"):
            konu = soru.replace(":", " ").split(" ", 1)[1].strip() if len(soru.split()) > 1 else ""
            if not konu:
                self.ekrana_yaz("Yapay Zeka: Lütfen araştırmak istediğin konuyu da yaz (Örn: araştır güneş).")
                return
            self.ekrana_yaz(f"[İnternette '{konu}' araştırılıyor...]")
            sonuc = internetten_arastir(konu)
            if sonuc:
                self.egitim_verisi.insert(0, [konu, sonuc])
                self.hafizayi_kaydet()
                self.ekrana_yaz(f"Yapay Zeka (Vikipedi & Hafızaya Kaydedildi): {sonuc}")
                self.konus(sonuc)
            else:
                cevap = f"'{konu}' hakkında bilgi bulamadım veya internet bağlantısı yok."
                self.ekrana_yaz(f"Yapay Zeka: {cevap}")
                self.konus(cevap)
            return

        if any(k in soru.lower() for k in ["saat kaç", "saat kac", "tarih ne"]):
            simdi = datetime.now().strftime("%d.%m.%Y - Saat %H:%M")
            cevap = f"Şu an tarih ve saat {simdi}"
            self.ekrana_yaz(f"Yapay Zeka: {cevap}")
            self.konus(cevap)
            return

        if soru.lower().startswith("not al:"):
            not_metni = soru[7:].strip()
            zaman = datetime.now().strftime("%d.%m %H:%M")
            with open(self.not_dosyasi, "a", encoding="utf-8") as f:
                f.write(f"[{zaman}] {not_metni}\n")
            cevap = f"Notunu kaydettim: {not_metni}"
            self.ekrana_yaz(f"Yapay Zeka: {cevap}")
            self.konus(cevap)
            return

        if soru.lower() in ["notları oku", "notlari oku", "notlarım"]:
            if os.path.exists(self.not_dosyasi):
                with open(self.not_dosyasi, "r", encoding="utf-8") as f:
                    icerik = f.read()
                self.ekrana_yaz(f"Kayıtlı Notların:\n{icerik}")
                self.konus("Kayıtlı notlarını ekrana getirdim.")
            else:
                cevap = "Henüz kayıtlı notun yok."
                self.ekrana_yaz(f"Yapay Zeka: {cevap}")
                self.konus(cevap)
            return

        if re.fullmatch(r'[\d\s\+\-\*\/\(\)\.]+', soru) and any(op in soru for op in ['+', '-', '*', '/']):
            try:
                sonuc = eval(soru)
                cevap = f"Sonuç {sonuc}"
                self.ekrana_yaz(f"Yapay Zeka: {cevap}")
                self.konus(cevap)
            except Exception:
                self.ekrana_yaz("Yapay Zeka: Bu işlemi çözemedim.")
            return

        en_yuksek_puan = 0
        secilen_cevap = ""
        for ornek_soru, ornek_cevap in self.egitim_verisi:
            puan = akilli_benzerlik(soru, ornek_soru)
            if puan > en_yuksek_puan:
                en_yuksek_puan = puan
                secilen_cevap = ornek_cevap

        if en_yuksek_puan >= 0.45:
            self.ekrana_yaz(f"Yapay Zeka (%{round(en_yuksek_puan*100)}): {secilen_cevap}")
            self.konus(secilen_cevap)
        else:
            cevap = f"Bunu henüz bilmiyorum. Öğretmek için turuncu butona bas veya 'araştır {soru}' yaz!"
            self.ekrana_yaz(f"Yapay Zeka: {cevap}")
            self.konus(cevap)

if __name__ == "__main__":
    YapayZekaUygulamasi().run()
