# Funkcionalna specifikacija – Windows Clipboard Manager

## 1. Cilj aplikacije
Razviti Windows desktop aplikaciju koja automatski prati promene sistemskog clipboarda, čuva istoriju kopiranih podataka i omogućava njihovo pronalaženje i ponovno korišćenje. Aplikacija radi u pozadini, nezavisno od drugih aplikacija.

## 2. Osnovni zahtevi
- Windows 10 i Windows 11.
- Distribucija kao jedan samostalan portable EXE fajl, bez instalacije, administratorskih prava, UAC zahteva ili dodatnih runtime instalacija. Pokretanje mora biti dozvoljeno poslovnom bezbednosnom politikom.
- Lokalni rad bez interneta, registracije i korisničkog naloga.
- Rad u system tray-u.
- Korisnički interfejs na engleskom jeziku.
- Podaci ostaju isključivo na računaru korisnika.

## 3. Automatsko praćenje clipboarda
Detektovati promene clipboarda nezavisno od načina kopiranja: Ctrl+C, Ctrl+X, Copy/Cut iz kontekstualnog menija, Copy dugmad, Copy Image, screenshotovi i programsko kopiranje. Ne pratiti pojedinačne pritiske tastera. Ne ometati standardne Copy/Paste funkcije.

## 4. Podržani sadržaj
- Plain Text: običan i višelinijski tekst, URL, kod, specijalni i Unicode karakteri.
- Rich Text: formatirani tekst, HTML, tabele, sadržaj iz Worda, Excela, Outlooka i browsera. Sačuvati dostupno originalno formatiranje.
- Images: screenshotovi, fotografije, slike iz browsera i drugih aplikacija, uključujući transparentnost kada je dostupna. Sačuvati originalnu dostupnu rezoluciju.
- Više formata istog sadržaja čuvati kao jednu logičku stavku.

## 5. Clipboard History
Za svaku stavku čuvati jedinstveni identifikator, originalni sadržaj, dostupne formate, tip, vreme kopiranja i poslednjeg korišćenja, veličinu, status pinovanja i izvornu aplikaciju kada se može pouzdano identifikovati. Istorija ostaje dostupna nakon zatvaranja i restartovanja. Najnovije stavke su na vrhu.

## 6. Duplikati
Identične vrednosti ne duplirati, već pomeriti postojeću stavku na vrh i ažurirati vreme kopiranja uz očuvanje pinovanja. Različite verzije i formatiranje ne smatrati automatski identičnim. Kopiranje iz same aplikacije ne sme izazvati petlju ili dodatne duplikate.

## 7. Korisnički interfejs
Moderan, jednostavan i kompaktan prozor.
- Header: naziv, Search, Settings, indikator aktivnog/pauziranog praćenja.
- Filteri: All, Text, Images, Links, Pinned.
- Lista: preview, ikona tipa, vreme kopiranja, izvor ako je poznat, Copy, Pin/Unpin, Delete. Thumbnail za slike i skraćeni preview dugih tekstova.
- Detail View za tekst: kompletan sadržaj, selekcija, kopiranje celog ili dela teksta, Copy as Plain Text.
- Detail View za slike: veći prikaz, zoom, dimenzije, Copy Image, Save Image As.

## 8. Ponovno korišćenje
- Copy Mode: izbor stavke vraća sadržaj u sistemski clipboard; korisnik koristi Ctrl+V.
- Paste Mode: vratiti sadržaj u clipboard, sakriti prozor i pokušati automatsko lepljenje u prethodno aktivnu aplikaciju. Ako bezbednosna ograničenja to spreče, ostaviti sadržaj u clipboardu za ručno lepljenje.

## 9. Keyboard shortcuts
| Shortcut | Funkcija |
|---|---|
| Ctrl+Alt+V | Globalno otvaranje istorije |
| Escape | Zatvaranje prozora |
| Arrow Up/Down | Navigacija kroz istoriju |
| Enter | Aktiviranje selektovane stavke |
| Delete | Brisanje selektovane stavke |
| Ctrl+F | Aktiviranje pretrage |

Globalni shortcut je podesiv. Prikazati obaveštenje ako postoji konflikt. Ostali navedeni shortcuti važe unutar prozora aplikacije.

## 10. System Tray
Zatvaranje glavnog prozora ne zaustavlja praćenje. Klik na ikonu otvara istoriju. Kontekstualni meni: Open Clipboard History, Pause Clipboard Monitoring, Resume Clipboard Monitoring, Clear History, Settings, Exit. Ikona razlikuje aktivno i pauzirano praćenje. Exit potpuno zaustavlja aplikaciju.

## 11. Search
Trenutna pretraga tokom unosa, bez razlikovanja velikih i malih slova, prema sadržaju teksta, URL-u i izvornoj aplikaciji kada je poznata. Radi zajedno sa filterima.

## 12. Pinned Items
Pinovane stavke dostupne su kroz Pinned filter, ostaju nakon restarta, ne brišu se automatski i mogu se neograničeno koristiti, ručno obrisati ili unpinovati.

## 13. Settings
### General
- Start automatically with Windows; Start minimized; Minimize to system tray.
- Close window after selecting an item; Default action: Copy or Paste; Global keyboard shortcut.

### History
- Maximum number of saved items: 25, 50, 100, 250, 500, 1,000, Unlimited.
- Maximum storage size; Maximum individual item size.
- Automatic deletion period: 24 hours, 7 days, 30 days, 90 days, Never.
- Remove duplicates; Save text; Save images; Save formatted content.
- Pinovane stavke izuzeti od automatskog brisanja. Poštovati ukupno ograničenje prostora i obavestiti korisnika ako se prostor ne može osloboditi bez brisanja pinovanih stavki.

### Appearance
- Light Mode; Dark Mode; Follow Windows Theme.
- Compact View; Comfortable View.

### Privacy & Security
- Pause clipboard monitoring; Excluded applications.
- Clear history; Clear history including pinned items.
- Local data storage location.

## 14. Privacy & Security
Clipboard može sadržati lozinke, API ključeve, tokene, lične i poslovne podatke.
- Čuvati podatke lokalno i zaštititi istoriju enkripcijom.
- Ograničiti pristup na trenutnog Windows korisnika.
- Poštovati dostupne oznake sadržaja koji nije namenjen istoriji clipboarda.
- Omogućiti trenutno pauziranje i izuzimanje aplikacija kada se izvor pouzdano identifikuje.
- Omogućiti brisanje istorije iz skladišta aplikacije.
- Bez slanja sadržaja eksternim servisima, telemetrije sadržaja i upisivanja sadržaja u logove.
- Ne garantovati automatsko prepoznavanje svih poverljivih podataka.
- Jasno obavestiti korisnika o čuvanju istorije pri prvom pokretanju.

## 15. Performance & Reliability
Minimalna potrošnja procesora i memorije u pozadini, brz odziv i otvaranje istorije, podrška za veliki broj stavki, više monitora i različite DPI postavke. Sprečiti više instanci. Pravilno raditi nakon Sleep/Hibernate režima, očuvati integritet istorije nakon neočekivanog zatvaranja, obraditi privremeno zaključan clipboard, ignorisati nepodržane formate i nastaviti rad nakon pojedinačnih grešaka. Nije moguće garantovati čuvanje svake vrednosti pri izuzetno brzim promenama ili zaključavanju clipboarda.

## 16. Portable EXE & Distribution
- Isporučiti jedan samostalan EXE fajl koji korisnik pokreće dvoklikom; nije installer niti self-extracting installer koji instalira aplikaciju.
- Sve potrebne zavisnosti uključiti u EXE; bez dodatnih fajlova za distribuciju, instalacije runtime-a, Windows servisa, administratorskih prava ili UAC zahteva.
- Aplikacija radi u kontekstu trenutnog korisnika. Istoriju i podešavanja čuvati u njegovom lokalnom korisničkom prostoru, nezavisno od lokacije EXE fajla.
- Opcionalni autostart samo uz saglasnost korisnika i ako ga poslovna politika dozvoljava.
- Za uklanjanje aplikacije korisnik bira Exit, briše EXE i po želji kroz Settings prethodno briše istoriju i podešavanja. Omogućiti uklanjanje autostart podešavanja.
- Ne zaobilaziti AppLocker, WDAC, antivirus ili druge korporativne kontrole. Ako je izvršavanje blokirano, potrebno je odobrenje IT službe.
- Korišćenje u firmi zahteva odobrenje prema pravilima zaštite poslovnih podataka.

## 17. First Launch
1. Prikazati kratko objašnjenje funkcionalnosti.
2. Obavestiti korisnika o privatnosti i čuvanju podataka.
3. Omogućiti aktiviranje praćenja.
4. Prikazati podrazumevani globalni shortcut.
5. Ponuditi automatsko pokretanje sa Windowsom.
6. Pokrenuti aplikaciju u system tray-u.

## 18. Acceptance Criteria
- Kopiranje teksta iz različitih aplikacija, uključujući kopiranje bez Ctrl+C.
- Kopiranje slika, screenshotova i formatiranog teksta.
- Ponovno korišćenje sadržaja, deduplikacija, pretraga, filteri, pinovanje i brisanje.
- Globalni shortcut, system tray, pauziranje i ponovno aktiviranje.
- Automatsko brisanje starih stavki i očuvanje istorije nakon restarta.
- Pokretanje jednog EXE fajla na čistom Windows računaru sa standardnim korisničkim nalogom, bez instalacije, dodatnih runtime-a, UAC zahteva i interneta, kada poslovna politika dozvoljava izvršavanje.
- Standardne Windows Copy/Paste funkcije ostaju neometane.
- Poštovanje dostupnih oznaka poverljivog sadržaja.
- Rad nakon Sleep/Hibernate režima.

## 19. Out of Scope
Cloud sinhronizacija, sinhronizacija između računara, korisnički nalozi, mobilna i web aplikacija, AI, OCR, snimanje ekrana i videa, čuvanje kopiranih fajlova i foldera.

## 20. Development Instructions
- Tehnologija i arhitektura nisu unapred definisane. Izabrati rešenje prema funkcionalnim zahtevima, performansama, stabilnosti i jednostavnosti portable distribucije.
- Nazivi u kodu, komentari, tehnička dokumentacija i korisnički interfejs na engleskom; komunikacija sa vlasnikom projekta na srpskom.
- Ne uvoditi dodatne funkcionalnosti bez prethodnog odobrenja.
- Naziv bilo kog AI razvojnog alata ne sme se pojaviti nigde u Git repozitorijumu: ni u kodu, komentarima, dokumentaciji, nazivima fajlova i foldera, `.gitignore`, konfiguraciji, commit porukama, granama ili metapodacima koje kontroliše projekat.
- Nijedan pomoćni fajl, lokalna konfiguracija, instrukcije, cache, log ili drugi artefakt AI razvojnog alata ne sme biti dodat u Git, commitovan niti pushovan. Takve fajlove držati van repozitorijuma ili koristiti lokalni `.git/info/exclude` (koji se ne verzioniše), bez unošenja njihovih naziva u `.gitignore`.
- Pre svakog commita i pusha proveriti staged sadržaj, nazive fajlova i commit poruke; ne menjati postojeću istoriju niti uklanjati obavezne organizacione evidencije bez odobrenja.
- Ne uklanjati obavezne licence, zakonska obaveštenja ili evidencije koje zahteva firma.
- Pre implementacije analizirati specifikaciju, predložiti arhitekturu i plan, identifikovati Windows ograničenja i predložiti rešenja.
- Pripremiti kompletnu aplikaciju, testove, samostalan portable EXE i dokumentaciju za pokretanje, build i održavanje.
