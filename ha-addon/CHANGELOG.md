# Zmiany

## 0.33.4

- Dodaj przepis: link skopiowany przyciskiem „Udostępnij” z Facebooka albo Instagrama (np. `facebook.com/share/r/…`) znowu się importuje. Nieudane importy z listy wystarczy „Ponów”.

## 0.33.3

- Promocje: gdy Biedronka wydaje tę samą gazetkę w dwóch wersjach (zwykłej i „Z ladą tradycyjną”), aplikacja czyta w nocy strony tylko zwykłej. Zostaje więcej miejsca na inne sklepy.

## 0.33.2

- Zakupy: odhaczanie, zmiana nazwy i usuwanie działają także wtedy, gdy właśnie importuje się przepis ze zdjęciami albo Home Assistant odpowiada wolno. „Cukierki” nie wpisują już do „W domu” cukru, a „oliwki” oliwy.
- Promocje: w nocy aplikacja czyta główne gazetki (także Biedronkę „Od wtorku” i „Od niedzieli”), a pomija zabawki, prezenty i alkohol. Promocje z gazetek bez daty końca znikają po 14 dniach. Gdy Gemini jest przeciążone, zdjęcia może odczytać Groq.
- Aplikacja i lista promocji wczytują się szybciej przy słabym zasięgu, a nowe zdjęcie przepisu od razu ma miniaturę. Serwer sprawdza logowanie, zanim zacznie przyjmować plik.

## 0.33.1

- Zakupy: usunięte, odhaczone i dopisane pozycje nie giną ani nie wracają, także bez zasięgu i gdy dopiszesz coś z przepisu zaraz po „Wyczyść listę”. „Cofnij” jest czytelne w każdym motywie, a długą listę z paragonu da się przewinąć palcem.
- Bez internetu widać plan tygodnia, a logowanie i wylogowanie mówią wprost, że brakuje połączenia.
- Czat nie zapisuje tego samego przepisu drugi raz, „Ugotowane!” pamięta odznaczone produkty, a „Przelicz na formę” ma pełną szerokość.

## 0.33.0

- Po „Ugotowane!” produkty z „W domu” użyte w przepisie są zaznaczone do usunięcia (lista do rozwinięcia, z „Cofnij”). W Zakupach można dopisać kilka pozycji naraz: „mleko, chleb, masło” albo wklejone w liniach.
- Przepisy: filtr „⏱️ do 30 min” w Filtrach. Stuknięcie w liczbę porcji otwiera przelicznik formy („tortownica 24 cm zamiast 26”).
- Home Assistant: o 20:00 przypomnienie, gdy przepis z planu na jutro trzeba zacząć wieczorem (namoczyć, zamarynować, rozmrozić; wyłącznik w Ustawienia → Informacje), i nowy czujnik sensor.przepisy_zakupy z liczbą pozycji do kupienia.

## 0.32.1

- Tryb gotowania: „✅ Ugotowane” po ostatnim kroku znów pokazuje panel z oceną, notatką i zdjęciem. Od wersji 0.28.0 otwierał się pod ekranem gotowania i nie było go widać.
- Czat: w jednej rozmowie można zadać dowolnie dużo pytań (AI pamięta ostatnie 20), wcześniej od 21. był już tylko błąd. Po wysunięciu klawiatury koniec ostatniej odpowiedzi nie chowa się pod polem wpisywania.
- Bezpieczeństwo: nowa biblioteka do zdjęć (stara miała znane luki), a aplikacja otwiera tylko formaty używane na stronach i w telefonach. Wczytują się też zdjęcia AVIF.

## 0.32.0

- Przepisy offline i zapamiętane ekrany (promocje, plan, Co ugotuję?) leżą teraz w większej pamięci telefonu (IndexedDB). Wcześniej przy wielu przepisach mogło zabraknąć miejsca i przestawała się zapisywać także lista zakupów offline i minutniki. Zapisane przepisy przenoszą się same.
- „W domu” lepiej rozpoznaje odmianę: czosnek/czosnku, jajka/jajek, ser/sera, mąka/mąki, ogórek/ogórki, feta/fety nie pokazują już fałszywego „brak”.
- „sól, pieprz” wymaga obu, tak jak „sól i pieprz”, a śmietana 18% nie zastępuje śmietany 30%.

## 0.31.2

- Wygląd: nowe domyślne wielkości (tytuły 90%, tekst 85%, reszta 95%) - takie, jakie ustawiłeś u siebie. Suwaki w Ustawieniach → Wygląd zostają, przycisk to teraz „Przywróć domyślne”.
- Ustawienia → Informacje: przy kalendarzu planu „zmień adres” - stary adres przestaje działać (gdy wyciekł), nowy trzeba wkleić w Home Assistant. Obecny adres po aktualizacji działa dalej.
- Domownicy: gazetki sprawdzą ręcznie najwyżej raz na godzinę, a listy ze zdjęciami wczytują się szybciej. Bezpieczeństwo: link do filmu z sieci domowej jest odrzucany, odpowiedzi mają nagłówki utwardzające, przyczyna odrzuconego zdjęcia trafia do logu.

## 0.31.1

- Propozycja planu tygodnia i pomysły z promocji są prywatne: domownik nie zobaczy cudzych wyników, a stare znikają z pamięci.
- Wysyłanie zdjęć (import, paragony, przepisy) i przywracanie kopii przerywa się od razu po przekroczeniu limitu rozmiaru, bez ładowania całego pliku do pamięci.

## 0.31.0

- Ustawienia → Konto i domownicy → „Statystyki korzystania” (tylko właściciel): kto ile czasu korzysta, ile przepisów dodał i ugotował, z czego korzysta najczęściej.
- Zużycie AI na osobę: do czego (import, czat, plan…), które AI odpowiadało, tokeny i ile razy trafiło na limit, z podziałem na klucze Gemini.
- Czas, ekrany, AI i zakupy aplikacja zaczyna liczyć od tej wersji; przepisy i gotowanie widać też wstecz.

## 0.30.1

- Zakupy: lista sama usuwa powtórzenia (np. dwa razy „Pomelo żółte”), także dopisane w Home Assistant albo z przepisu.
- Zakupy: produkt dopisany znowu do kupienia znika z „Kupione - już w domu”.
- Zakupy i „W domu”: w każdym dziale pozycje są alfabetycznie.

## 0.30.0

- Ustawienia: na samym dole szarym tekstem numer wersji aplikacji (np. „Smocza strawa 0.30.0”).
- Zakupy: „Kupione - już w domu” podzielone na działy sklepu, w tej samej kolejności co lista do kupienia.

## 0.29.3

- Bezpieczeństwo: za duża strona, zdjęcie albo kopia ZIP są odrzucane, zanim zapchają pamięć lub dysk dodatku; yt-dlp aktualizuje się tylko do wydań starszych niż 3 dni, sprawdzonych skrótem.
- Logowanie przez adres Tailscale: blokada po złych hasłach dotyczy jednego urządzenia, a nie wszystkich naraz; ciasteczko sesji ma flagę Secure.
- Zakupy offline: zmiany z kolejki nie giną, gdy po powrocie sieci sesja wygasła albo dodatek się aktualizuje. Gdy na telefonie zaloguje się inna osoba, nie zobaczy cudzej listy, czatu, szkiców ani zapamiętanych ekranów.

## 0.29.2

- Zakupy: chemia ogrodowa (Miedzian, nawozy, opryski, środki ochrony roślin, ziemia do kwiatów) trafia do działu „Chemia i dom”, a nie do „Warzywa i owoce” przez słowa typu „do drzewek owocowych”.

## 0.29.1

- Porządki → Znajdź podwójne składniki: „To różne produkty” jest zapamiętane - ta sama para (np. „makaron” i „mąka”) nie wraca przy kolejnym wyszukiwaniu.

## 0.29.0

- Porządki → Popraw rozmazane zdjęcia: przepisy, dla których strona źródłowa nie ma większej wersji zdjęcia, są na liście z miniaturą. Stuknięcie pokazuje podobne zdjęcia z internetu do wyboru („Pokaż inne”, „Własne zdjęcie”), a „Zostaw obecne zdjęcie” chowa przepis z listy.
- Ponowne stuknięcie „Popraw rozmazane zdjęcia” nie sprawdza drugi raz tych samych zdjęć.

## 0.28.7

- Porządki: długie napisy na przyciskach zawijają się do drugiej linii zamiast wyjeżdżać poza ramkę.

## 0.28.5

- Przepisy: przyciski w nagłówku mają podpisy - „Widok” (z rysunkiem obecnego układu) i „🎲 Losuj”.
- Panel widoku „Jak pokazać przepisy?”: 2 × 2, przy każdym układzie rysunek i opis (np. „3 w rzędzie”), wybrany podświetlony.

## 0.28.4

- Jak używać: tematy w jednej zwartej karcie (niższe wiersze, mniejsza czcionka) - wszystkie mieszczą się na jednym ekranie iPhone'a.

## 0.28.3

- Czat: przy otwartej klawiaturze mniejszy odstęp między polem a systemowym paskiem iPhone'a (˄˅✓).

## 0.28.2

- Dodaj → Ostatnie importy: w panelu pod „⋯” widać wprowadzony adres, z „Kopiuj adres” i „Otwórz link”.
- Czat: po stuknięciu w pole widać ostatnią wiadomość, a nie początek rozmowy.

## 0.28.1

- Czat na iPhonie: stuknięcie w pole od razu chowa pasek zakładek, a pole siedzi tuż nad klawiaturą
  (także w aplikacji z ekranu głównego, gdzie wcześniej nie wykrywało klawiatury i widok uciekał w górę).
- Dodaj → Ostatnie importy: zwarty wiersz z miniaturą i nazwą przepisu zamiast linku,
  „Usuń z listy” i „Usuń przepis” pod „⋯”.
- Zakupy: bez menu „⋯” - „Wyczyść listę” widać od razu na dole listy (z Cofnij).

## 0.28.0

Zbiorcze poprawki wyglądu i wygody (lista Dariusza + audyt UX).

- Przepisy: przycisk obok kostki zmienia widok listy (lista, małe, średnie, duże kafelki), wybór zostaje.
  Rząd kategorii zanika na krawędzi, gdy jest więcej do przewinięcia.
- Przepis: powiększanie treści dwoma palcami (zapamiętane). Porcje słownie („4 porcje”), „Nie wygaszaj ekranu”
  w menu ⋯, niski pasek „Znajdź zdjęcie”, równa kolumna składników z „brak”, „Gotuj” zwija się do ikony
  po przewinięciu i nie zasłania treści ani minutnika.
- Tryb gotowania: pod krokiem tylko składniki z jego sekcji, lepsze dopasowanie odmian (cukier/cukru);
  pasek minutnika nie zasłania kroku i ma krótszy opis.
- Czat: podpowiedzi zawijają się w kilka rzędów; przy klawiaturze rozmowa zostaje widoczna nad polem.
- Dodaj: przy gotowym imporcie „usuń z listy” i „usuń przepis” (z Cofnij); zrozumiały komunikat błędu;
  wyłączony „Importuj” wyraźnie szary. Nowy i edytowany przepis zapisuje się jako szkic i wraca po zmianie zakładki.
  Krótsze podpowiedzi w formularzu (reszta pod „?”).
- Zakupy i W domu: działy jako zaokrąglone, półprzezroczyste karty. „Usuń kupione” przy nagłówku kupionych,
  „Wyczyść listę” pod ⋯, podpowiedź o gestach tylko na początku. Komunikaty z „Cofnij” na dole ekranu.
- Plan: zaczyna od dziś (minione dni zwinięte), przepis dodaje się z panelu od dołu. Plan od AI: miniatury,
  stuknięcie otwiera przepis, a propozycja zostaje po zamknięciu lub powrocie.
- Co ugotuję?: promocje przy przepisie jako krótkie podsumowanie.
- Promocje: produkt z tekstu gazetki i ten sam ze strony gazetki łączą się w jedną pozycję ze zdjęciem.
  Nocą AI czyta do 150 stron gazetek (było 50), więc więcej produktów dostaje zdjęcie i cenę.
- Ustawienia: krótka lista grup, każda na osobnej podstronie. „Jak używać”: tematy rozwijane stuknięciem.
- Ikona 🗓️ zamiast 📅 (iPhone pokazywał „JUL 17”); przy otwartym „Więcej” podświetlona tylko ta zakładka.

## 0.27.5

- Lista przepisów: tło motywu nie urywa się już pod nagłówkiem. Pole szukania dostaje pełniejsze tło
  dopiero po przewinięciu, gdy lista chowa się pod nim.

## 0.27.4

- iPhone: powrót do paska stanu z 0.27.1. Tło pod godziną w iOS 26 włączało z powrotem rozmycie góry ekranu,
  więc zostaje ciemny pasek, ale bez rozmycia. Trzeba znowu usunąć i dodać ikonę.
- Efekty: przy przewijaniu listy przepisów chipy filtrów i zdjęcia nie prześwitują już nad polem szukania.

## 0.27.3

- „Co ugotuję?” i „Promocje” otwierają się od razu z ostatnio pobranymi wynikami (zapamiętanymi w telefonie),
  a świeże dane z serwera podmieniają się w tle. Przez Tailscale albo w trakcie aktualizacji dodatku
  ekran nie wisi już na „Ładowanie…”.
- Gdy nie ma zapamiętanych wyników, a serwer nie odpowiada przez 15 sekund albo zwraca błąd, ekran pokazuje
  komunikat i przycisk „Spróbuj ponownie” zamiast wiecznego ładowania.
- Plakietki promocji przy składnikach też pokazują się od razu z pamięci telefonu; chwilowy błąd serwera
  nie chowa ich już na 5 minut.

## 0.27.2

- iPhone (aplikacja z ekranu głównego): koniec z czarnym paskiem pod godziną i baterią - tło motywu
  i efekty sięgają do samej góry ekranu, jak w Safari. Tytuł zaczyna się tuż pod godziną, przewijana
  treść chowa się pod lekką zasłoną w kolorze tła. Żeby zadziałało, trzeba raz usunąć ikonę
  z ekranu głównego i dodać ją ponownie (iOS czyta to ustawienie tylko przy dodawaniu ikony).

## 0.27.1

- Ikona „Dodaj” na dolnym pasku to teraz plus w kolorze tekstu - dobrze widoczny też po ciemku.
- Efekty: pasek wyszukiwania nie zasłania już drobinek (też w „Subtelne”) i miękko przechodzi w tło.
- Efekty „Na bogato”: poświata wybranego chipa (Wszystkie, Ulubione…) nie jest już ucinana od góry i dołu; wyłączony „Importuj” jest wyraźniejszy.

## 0.27.0

- Motywy kolorów: Ustawienia → Wygląd → Motyw. Do wyboru Klasyczny (dotychczasowy pomarańcz), Smocze złoto,
  Leśne zioła, Księga czarów, Eliksir i Lodowy smok, każdy w wersji jasnej i ciemnej. Pod kafelkami
  wybór trybu: jak w telefonie, zawsze jasny albo zawsze ciemny. Ustawienie dotyczy tego telefonu.
- Efekty motywu: Bez, Subtelne (domyślnie: gradienty na przyciskach, połysk na „Gotuj”, drobinki
  nad listą przepisów) albo Na bogato (żywe tło z fakturą motywu, przezroczyste karty z poświatą,
  mieniące się tytuły, iskry/śnieg/liście/bąbelki na całym ekranie poza trybem gotowania).
  Zmiana motywu rozlewa się kołem od stukniętego kafelka. Ograniczony ruch w iOS wyłącza animacje.
- iPhone (aplikacja z ekranu głównego): ten sam odstęp 8 px pod nagłówkiem na każdym ekranie
  (Przepisy, Dodaj, Zakupy, Plan, Ustawienia). Kostka losowania nie podnosi już nagłówka Przepisów.

## 0.26.5

- iPhone (aplikacja z ekranu głównego): jeszcze mniej miejsca nad nagłówkiem - tytuł tuż pod paskiem stanu,
  niższy pasek nagłówka (36 px) i mniejszy odstęp nad wyszukiwarką na liście przepisów. Pasek chroniący
  przed rozmyciem iOS jest teraz niewidoczny, więc nie zajmuje miejsca.

## 0.26.4

- iPhone (aplikacja z ekranu głównego): mniej pustego miejsca nad nagłówkiem ekranu - tytuł
  zaczyna się zaraz pod paskiem stanu (ok. 10 px wyżej niż w 0.26.3).

## 0.26.3

- iPhone: pasek pod paskiem stanu z 0.26.2 miał w aplikacji z ekranu głównego wysokość 0 (iOS 26 nie podaje
  tam marginesu), więc góra ekranu dalej była rozmyta. Teraz ma co najmniej 12 px, a treść zaczyna się pod nim.

## 0.26.2

- iPhone (iOS 26, aplikacja z ekranu głównego): górna część każdego ekranu nie jest już rozmyta.
  Pod paskiem stanu jest teraz cienki pasek w kolorze tła, przy którym Safari nie rozmywa nagłówków
  (Dodaj przepis, Zakupy, przycisków w przepisie).

## 0.26.1

- Ostrzejsze zdjęcia przepisów. Przy imporcie aplikacja bierze zdjęcie z danych przepisu
  (zwykle pełny rozmiar), z kilku rozmiarów na stronie wybiera największy, a adresy miniatur
  (WordPress „-300x200”, „?w=300”, Blogger, Wix) zamienia na pełną wersję. Z filmów TikTok/Instagram
  bierze największą okładkę. Szukanie zdjęć w internecie pomija rozmazane, gdy są lepsze.
- Przepis z rozmazanym zdjęciem ma pod nim „Zdjęcie jest w słabej jakości · 🔍 Znajdź lepsze”.
- Ustawienia → Porządki → „🖼️ Popraw rozmazane zdjęcia”: szuka na stronie źródłowej tego samego
  zdjęcia w większym rozmiarze i podmienia je tylko wtedy, gdy to na pewno to samo zdjęcie.

## 0.26.0

- Czat nie gubi rozmowy: po wysłaniu pytania można przejść na inną zakładkę, odpowiedź przychodzi
  dalej i czeka po powrocie. Rozmowa zostaje też po zamknięciu aplikacji (do „Nowa rozmowa”);
  gdy aplikacja zamknie się w trakcie odpowiedzi, jest „Spróbuj ponownie”.
- Ustawienia → Wygląd: nowa grupa „Czat” (dymki i karty przepisów w czacie) i dymki czatu w podglądzie.
  Karty przepisów w czacie są domyślnie mniejsze niż na liście przepisów.

## 0.25.5

- Ekran aktualizacji: zamiast ikonki 🔄 smok z logo miesza w kotle – nad kotłem unosi się para,
  w zupie bulgocze, pod kotłem migocze ogień. Nowe teksty w klimacie D&D i smoczej kuchni
  („Smok warzy nową miksturę”, a pod spodem co 5 s losowy dopisek z questu smoka). Ten sam smok na ekranie startowym, gdy serwer nie odpowiada.

## 0.25.4

- Ekran ładowania z logo smoka i nazwą „Smocza strawa” zamiast samego napisu „Ładowanie…”,
  przy starcie aplikacji i na stronach, które czekają na dane.
- Aplikacja otwiera się od razu: nie czeka na serwer z logowaniem, a lista przepisów rysuje się
  z pamięci telefonu i odświeża w tle.
- Zapytania wolniejsze niż 1 s trafiają do logu dodatku (łatwiej sprawdzić, czy czeka serwer, czy sieć).

## 0.25.3

- Przepis: górny pasek (Wróć, Inny, serce, …) zostaje na górze z pełnym tłem. Na iPhonie z iOS 26
  przyciski nie są już rozmyte i wyblakłe zaraz pod paskiem stanu, a zdjęcie przewija się pod paskiem.

## 0.25.1

- Minutnik nie ginie, gdy dodatek się zrestartuje albo zaktualizuje w trakcie gotowania: powiadomienie
  z Home Assistant przyjdzie o czasie, a jeśli czas minął w trakcie restartu, przyjdzie od razu z dopiskiem.
- Link „źródło” w przepisie przyjmuje tylko adresy http/https; adres bez „https://” dostaje go sam.
- Domownik nie może już anulować minutnika właściciela.

## 0.25.0

- Spiżarnia nazywa się wszędzie „W domu” (Zakupy, Ustawienia, Co ugotuję?, Pomoc, komunikaty).
- „Zawsze w domu” (sól, olej…) przeniesione z Ustawień na dół Zakupy → W domu: kafelek „＋ dodaj”,
  ✕ usuwa, a produkt z listy przeniesiesz stuknięciem i „🧂 Zawsze w domu - nie kończy się”.
- W „W domu” przycisk „🥕 Co z tego ugotuję?”; w Ustawieniach zostaje jedna sekcja „W domu” (paragon).
- Wpisane ręcznie „mleko” nie zmienia się już w „mleka”, gdy w bazie jest inna odmiana nazwy.

## 0.24.7

- iPhone: stuknięcie w pole do pisania (np. „Nowy wariant przepisu”) już nie powiększa ekranu. Pola mają
  zawsze co najmniej 16 px, także gdy „Tekst” w Ustawieniach → Wygląd jest poniżej 100%.

## 0.24.6

- Przepis: marka albo odmiana z „W domu” pasuje do składnika z rodzajem przed nią, np. „almette” do
  „serek almette lub bieluch”, „feta” do „sera feta”, „spaghetti” do „makaronu spaghetti”.

## 0.24.5

- Promocje: przy akcjach na kilka sztuk rabat jest liczony na sztukę. „Drugi 80% taniej” pokazuje -40%,
  „2+1” -33%, „1+1” -50%, „-50% na drugi” -25%.

## 0.24.4

- Promocje: gdy zamiast ceny gazetka podaje opis akcji („drugi tańszy produkt 80% taniej”), opis jest
  pod nazwą mniejszą czcionką, a nazwa produktu ma pełną szerokość (wcześniej ściskała się do jednego słowa w linii).
- Zakupy i przepis: długa plakietka promocji zawija się zamiast wychodzić poza ekran.
- Panele wysuwane od dołu (np. szczegóły promocji) zamykają się przeciągnięciem w dół, a strona pod
  panelem już się przy tym nie przesuwa.

## 0.24.3

- Przepis: produkt z „W domu” nie ma już znacznika „brak”, gdy w przepisie stoi w innej formie
  albo z dodatkowym słowem („karkówka” w domu = „1 kg karkówki wieprzowej”).
- Przepis: „sól i pieprz” nie jest brakiem, gdy oba są w domu lub w „Zawsze w domu”
  („masło lub margaryna” wystarczy jedno z nich). To samo w „Co ugotuję?” i przy dopisywaniu do zakupów.

## 0.24.2

- Zakupy: Nutella, masło orzechowe i kremy czekoladowe w Słodyczach, pieluszki, chusteczki i kosmetyki
  w „Chemia i dom”.
- Zakupy: AI podpowiada dział także po odświeżeniu listy z HA (tak odświeża ją telefon właściciela)
  i używa szybszego modelu z limitem czasu, więc pozycja z „Inne” szybciej trafia na swoje miejsce.

## 0.24.1

- Zmiana pozycji w Zakupach i nazwy w spiżarni: klawiatura wysuwa się od razu, bez stukania w pole.

## 0.24.0

- Zakupy: lepsze działy sklepu. Liczy się słowo-produkt, a nie przymiotnik: „Bagiety czosnkowe”
  są w Pieczywie (nie przy czosnku), „mielony pieprz” w Przyprawach. Słownik zna więcej produktów
  (mozzarella też z jednym „z”, gorgonzola i inne sery, pomelo i inne owoce, pasztet i wędliny,
  wafle, cukierki, chipsy, pieczywo).
- Zakupy: gdy słownik nie zna produktu („Inne”), AI w tle podpowiada dział i aplikacja go zapamiętuje.
  Po odświeżeniu listy pozycja jest już w swoim dziale. Dotyczy też pozycji, które już są na liście.

## 0.23.0

- Ustawienia → Wygląd: podgląd przykładowego przepisu (tytuł, kcal, składniki z kółkami, krok
  z minutnikiem, tekst trybu gotowania i pastylka minutnika). Każda zmiana −/+ od razu widać w podglądzie.
- Stuknięcie elementu w podglądzie wybiera jego grupę (obwódka) i pokazuje pod podglądem jej −/+.
  Stuknięcie tła podglądu = Odstępy.

## 0.22.1

- Promocje: dokładniejszy produkt musi mieć całą nazwę w gazetce, słowo po słowie. „Sok NFC imbir
  z cytryną” nie trafia już do „soku z cytryny”, choć AI opisało go jako zwykły „sok”.
- Promocje: bez cen „0,01 zł”. Blix przy części ofert Kauflandu podaje grosz zamiast prawdziwej
  ceny (np. cukier puder, sok, śmietanka) - takie oferty nie trafiają już na listę ani do plakietek.

## 0.22.0

- Zakupy: przytrzymaj pozycję na liście „Do kupienia”, żeby zmienić jej tekst (nazwę, ilość).
  Stuknięcie dalej odhacza, przesunięcie w lewo dalej usuwa. Po zmianie dział sklepu i plakietki
  promocji dobierają się od nowa, a pozycja wysłana do Home Assistant zmienia się też tam.
- W domu: nazwę produktu zmienisz przytrzymaniem albo „✏️ Zmień nazwę” w panelu terminu
  (np. literówka z paragonu). Termin zużycia zostaje.

## 0.21.0

- Ustawienia → Porządki → „Znajdź podwójne składniki” nie proponuje już łączenia odmian
  jednego produktu: „twaróg”, „twaróg chudy”, „twaróg półtłusty” i „twaróg sernikowy” zostają osobno.
  Łączone są tylko te same nazwy w innej formie lub szyku („pierś z kurczaka” = „kurczak piersi”) i synonimy.
- Każda propozycja to karta: odznaczasz nazwy, które są innym produktem, wybierasz nazwę, która zostanie,
  i stukasz „Połącz”. „To różne produkty” chowa propozycję.
- Długie propozycje zawijają się na iPhonie zamiast wychodzić poza przycisk.

## 0.18.0

- Kilka kluczy Gemini: nowe pola `gemini_api_key_2` i `gemini_api_key_3` w konfiguracji dodatku.
  Gdy klucz wyczerpie darmowy limit (albo jest nieprawidłowy), aplikacja od razu pyta następnym.
- Nowe AI: Grok (xAI) - pola `xai_api_key` i `xai_model`.
- Kolejność AI do ustawienia w opcji `ai_order` (domyślnie Gemini → Grok → Groq → Mistral → Claude).
  Ustawienia → Informacje pokazuje tę kolejność i liczbę kluczy Gemini. W logu dodatku widać, które AI odpowiedziało po błędzie poprzedniego.

## 0.17.0

- Sklepy odznaczone w Promocjach nie pokazują się już nigdzie: ani w plakietkach w Zakupach,
  ani przy składnikach przepisu, ani w „Z promocji” w Co ugotuję? To jeden wspólny wybór sklepów.
- Zakupy: gdy produkt jest w promocji w kilku wybranych sklepach, widać plakietkę z każdego sklepu.
- Mniej złych cen: promocja na ogólny produkt („sok”) nie trafia do dokładniejszego
  („sok z cytryny”), jeśli nazwa z gazetki nie mówi o cytrynie.

## 0.16.4

- Logo: nowy obrazek z większym smokiem przy kociołku.

## 0.16.3

- Nowa nazwa aplikacji: **Smocza strawa** (ikona na ekranie głównym, tytuł karty,
  ekran logowania, obrazek „Udostępnij”, nazwa dodatku w Home Assistant). Zakładka
  „Przepisy” zostaje, bo to lista przepisów. Adres, slug dodatku i dane się nie zmieniają.
  Na iPhonie nazwa pod ikoną zmieni się dopiero po ponownym dodaniu do ekranu głównego.
- Nowe logo: smocza spiżarnia ze smokiem mieszającym w kociołku (ikona na ekranie głównym, w karcie przeglądarki
  i w Home Assistant).

## 0.16.2

- Sekcje składników zawsze razem: gdy AI zostawi składniki przemieszane, aplikacja sama
  je grupuje, więc np. „Sos” nie pojawia się dwa razy (przegląd sekcji, przycisk w edycji
  i import). AI dostało też wyraźniejsze polecenie: każda część raz, bez części z jednym
  drobnym składnikiem.
- Przepisy już zapisane z rozbitą sekcją wracają do przeglądu w Ustawienia → Porządki →
  „🧩 Podziel przepisy na sekcje”.

## 0.16.1

- Ten sam produkt pod inną nazwą się nie dubluje: „Kurczak piersi” i „Pierś z kurczaka”,
  „pomidory” i „2 kg pomidorów” to jedno (odmiana, szyk wyrazów i ilość się nie liczą).
  Przy dopisywaniu do listy zakupów widać „Już jest na liście” i „Dodaj” nie tworzy kopii
  (kupione wcześniej wraca na listę); „Dodaj osobno” dopisuje mimo to. Podpowiedź pokazuje
  też, gdy produkt jest w spiżarni.
- Dwie podobne pozycje, które już są na liście (np. jedna dopisana w Home Assistant),
  łączy „Połącz” (z „Cofnij”).
- Spiżarnia: dopisanie produktu pod inną nazwą nie tworzy drugiego, a dopisanie go do
  zakupów zabiera ze spiżarni także wersję z inną nazwą.

## 0.16.0

- Spiżarnia osobno od listy zakupów: w Zakupach przełącznik „Do kupienia | W domu”.
  „W domu” pokazuje, co masz, w działach jak w sklepie, z „⏰ Zużyj najpierw” na górze.
  Stuknięcie produktu: termin zużycia albo „Kończy się – dopisz do zakupów”; przesunięcie
  w lewo: „Zużyte” (z „Cofnij”).
- Odhaczenie na liście zakupów od razu dopisuje produkt do spiżarni (też wpisany ręcznie
  i odhaczony w Home Assistant). Trafia tam tylko jedzenie – chemia i rzeczy dla domu nie.
  „Cofnij” albo odznaczenie zabiera produkt ze spiżarni.
- Dopisanie do listy zakupów (ręcznie, z promocji, w Home Assistant) znaczy „nie mam” –
  produkt znika ze spiżarni.
- „📷 Dodaj z paragonu” (Ustawienia → Spiżarnia, domyślnie wyłączone, osobno dla każdego
  konta): AI odczytuje zdjęcie paragonu (1–3 części) – produkty, wagę, sugerowany termin.
  Przed dodaniem sprawdzasz listę; poprawione nazwy aplikacja zapamiętuje na następny paragon
  z tego sklepu. Do 10 paragonów dziennie, zdjęcia nie są zapisywane.
- „Co ugotuję?” szuka przepisów w spiżarni (link „Zmień” prowadzi do Zakupy → W domu).
- „Jak używać” i README opisują spiżarnię, paragony, sekcje, wybór zdjęcia i ekran
  „Trwa aktualizacja”.

## 0.15.0

- Ustawienia → Porządki → „🧩 Podziel przepisy na sekcje”: przegląd wszystkich przepisów
  bez sekcji po kolei. Po lewej przepis teraz, po prawej propozycja AI (sekcje i poprawiona
  kolejność kroków, przeniesione kroki oznaczone ↕), pod spodem „✕ Pomiń” i „✓ Akceptuj”.
  Propozycję dla następnego przepisu AI liczy już w tle. Pominięte nie wracają
  (chyba że „Przejrzyj jeszcze raz pominięte”).

## 0.14.0

- Sekcje w składnikach i krokach, np. „Omlet” i „Krem do omleta”: w edycji przyciski
  „+ Sekcja” pod składnikami i krokami, nagłówek sekcji przeciąga się za ⠿ jak składnik.
  Przepis i tryb gotowania pokazują składniki i kroki pogrupowane, więc każdą część
  można przygotować na blacie osobno.
- Import przez AI sam dzieli przepis na części (gdy danie je ma).
- Stare przepisy: w edycji „✨ Podziel składniki i kroki na sekcje (AI)” – AI grupuje
  składniki i kroki i poprawia wyraźnie złą kolejność kroków. Nic się nie zapisuje
  bez „Zapisz”.
- Przeciąganie kroków i składników na iPhonie: strona nie przewija się w trakcie
  przeciągania, a palec nie „gubi” wiersza przy przechodzeniu przez nagłówek sekcji.

## 0.13.2

- „Edytuj przepis” nie wisi już na „Ładowanie…”: gdy telefon zgubi połączenie (np. po powrocie
  z galerii zdjęć), formularz otwiera się z przepisu zapamiętanego w telefonie, a jeśli go tam nie ma,
  pokazuje komunikat i przycisk „Spróbuj ponownie”.
- Odczyty z serwera są raz powtarzane po zerwanym połączeniu, zanim aplikacja pokaże błąd.

## 0.13.1

- Podczas aktualizacji dodatku albo restartu Home Assistanta zamiast czarnego ekranu jest ekran
  „Trwa aktualizacja”. Aplikacja co 3 s sprawdza serwer i sama się odświeża, gdy wróci
  (w formularzu przepisu tylko chowa ekran, żeby wpisany tekst nie przepadł).
  „Pracuj bez połączenia” pozwala w tym czasie korzystać z listy zakupów i zapisanych przepisów.
- Przy otwieraniu aplikacji od razu widać tło w kolorze aplikacji i „Ładowanie…”, a gdy skrypt
  aplikacji nie wczyta się w 10 s, też pokazuje się „Trwa aktualizacja”.
- Błędy AI (np. Gemini nie odpowiada) nie włączają tego ekranu - tylko prawdziwy brak serwera.

## 0.12.1

- Wybór zdjęcia przepisu: gdy żadne nie pasuje, są teraz przyciski „🔄 Pokaż inne” (szuka kolejnych,
  innym zapytaniem i bez zdjęć, które już były) i „📷 Własne zdjęcie” (wgrywa zdjęcie z telefonu).
  „Zamknij” chowa propozycje jak dawniej.

## 0.12.0

- Ustawienia → Wygląd: własna wielkość tytułów, tekstu, składników i zakupów, małych napisów,
  trybu gotowania, minutnika, kółek do odhaczania i odstępów, każda osobno, co 5% (50–200%).
  Działa od razu i zostaje w telefonie; „Przywróć 100%” cofa wszystko.
- Ustawienia wyglądu (z wielkością ekranu) trafiają do logu dodatku i do pliku appearance.json,
  żeby było wiadomo, co jest ustawione.

## 0.11.1

- Składniki w przepisie i lista zakupów mają mniejsze litery, takie jak linijka z kaloriami, i mniejsze kółka do odhaczania.
- Mniejsze odstępy między akapitami, nagłówkami, ramkami i krokami; mniejsze przyciski −/+ przy porcjach.

## 0.11.0

- Konta dla domowników (Ustawienia → Konta): właściciel dodaje konto z nazwą i hasłem.
  Przepisy są wspólne; plan posiłków, lista zakupów, spiżarnia, ulubione, oceny i dziennik
  gotowania każdy ma swoje. Domownik zmienia i usuwa tylko przepisy, które sam dodał,
  i nie widzi kopii zapasowych ani Home Assistant (lista w HA, kalendarz, czujnik
  i powiadomienia z minutników zostają przy właścicielu).
- Logowanie: nazwa konta + hasło. Właściciel loguje się jak dotąd hasłem z opcji dodatku
  (nazwę można zostawić pustą albo wpisać swoją - zmienisz ją w Ustawieniach → Konta).
  Dotychczasowe dane zostają przy właścicielu, zapamiętane logowanie działa dalej.
- Domownik może zmienić swoje hasło w Ustawieniach.

## 0.10.1

- Ustawienia → Promocje: przełącznik „Ceny z gazetek przy składnikach” (zapamiętany w telefonie)
  chowa żółte cenówki w przepisach i na liście zakupów.
- Poprawka: cena z gazetki trafia do składnika tylko wtedy, gdy nazwa produktu do niego pasuje
  (wcześniej sól i pieprz mogły dostać cenę schabu, bo AI źle opisało produkt).

## 0.10.0

- Nowy wygląd do kuchni: większe pola do odhaczania składników i zakupów (okrągłe, cały wiersz
  do stuknięcia), większe litery na listach i w trybie gotowania, czytelniejsze kolory (kontrast AA).
- Minutnik: ciemna pastylka z paskiem postępu i przyciskiem „+1” (dodaje minutę, przypomnienie w HA też),
  żółty w ostatniej minucie, czerwony po czasie. Nie zasłania już pola wpisywania w czacie.
- Przy składnikach, których nie ma w spiżarni, jest czerwony znaczek „brak”; promocje mają żółtą cenówkę.
- Przepis: przycisk „👨‍🍳 Gotuj” w rogu ekranu zamiast przycisku nad krokami.
- Tryb gotowania: pasek postępu kroków, odhaczanie składników przed startem, większe przyciski.
- Czat: animowane „piszę…”, pole rośnie z treścią, okrągły przycisk wysyłania.

## 0.9.8

- Import przy przeciążonym Gemini nie trwa już kilkanaście minut: jedno AI ma najwyżej
  ok. 3 minuty (razem z ponownymi próbami), potem import od razu pyta następne (Groq, Mistral).

## 0.9.7

- Import nie wisi już bez końca na „czytam przepis…”: każde zapytanie do AI w tle ma limit
  czasu, a import trwający ponad 15 minut kończy się błędem z przyciskiem „Ponów”.
- W „Ostatnich importach” można anulować trwający import („anuluj”) i usunąć nieudany
  („usuń z listy”).

## 0.9.6

- Promocje: wybór działu (np. tylko „Mięso i ryby”), przycisk × w wyszukiwaniu,
  wybrane sklepy, grupy i dział zapamiętane w telefonie (też w „Z promocji”).
- Ulubione: w okienku produktu „⭐ Ulubione” – takie produkty (każda marka, np. każda herbata)
  są na górze w sekcji „⭐ Ulubione w promocji”.
- Trafniejsze ikonki (herbata ☕, jajka 🥚, kurczak 🍗…), dział po pełnej nazwie
  („owoce mrożone” to mrożonki); przy czytaniu stron AI musi zaznaczyć produkt (wycinki).

## 0.9.5

- Promocje pogrupowane w działy jak w sklepie (warzywa, pieczywo, mięso…), w dziale największe
  rabaty na górze; rabat w % widać przy cenie.
- Miniaturka przy produkcie: wycinek z gazetki (AI zaznacza produkt na stronie czytanej nocą),
  a gdy go nie ma – ikonka działu.
- Bez ceny doklejonej do nazwy i bez powtórzeń tego samego produktu z dwóch gazetek.

## 0.9.4

- Czat zna promocje: gdy pytasz o promocje albo sklep (np. „obiad z mięsa z promocji
  z Kauflandu”), AI dostaje aktualne jedzenie w promocji z cenami i proponuje z niego dania.

## 0.9.3

- „Co ugotuję?” → „Z promocji”: przyciski sklepów – schowany sklep znika z plakietek,
  a przepis tylko z jego promocjami znika z sekcji; „Nowe pomysły” zaczynają od wybranych sklepów.

## 0.9.2

- Promocje: z Blixa tylko oferty z ceną (krótsza lista, 2–3 razy mniej pracy dla AI);
  gazetki odczytane wcześniej bez cen są czytane jeszcze raz.
- Promocje: gazetki czytane na zmianę ze wszystkich sklepów, żeby Kaufland nie czekał
  na wszystkie gazetki Biedronki; na ekranie widać, którą gazetkę AI teraz czyta.
- Czytanie gazetek najpierw lżejszym modelem Gemini (wyższe darmowe limity).
- Promocje: nocą (1:00–6:00) AI czyta obrazki stron głównych gazetek tygodnia z Blixa,
  do 50 stron na noc, i dopisuje produkty z cenami; strony już przeczytane pomija.
- Promocje: tylko jedzenie, pieluchy i chusteczki dla dzieci oraz środki czystości, zawsze z ceną;
  przyciski 🍎 Jedzenie / 👶 Dziecko / 🧽 Czystość chowają grupę na liście.

## 0.9.1

- Lista zakupów: „Wyślij do HA” nie kończy się błędem 400, gdy lista zadań w HA
  nie obsługuje opisu pozycji (wysyłka ponawiana bez opisu).
- iPhone: pole daty nie wystaje poza okno.
- Aktualizacje zależności: FastAPI 0.162.0, SQLAlchemy 2.1.6, pytest 9.2.0,
  ruff 0.17.3, pakiety frontendu (grupa „all”) oraz akcje GitHub
  (upload-artifact 7, docker/build-push-action 7, docker/login-action 4).

## 0.9.0

- Promocje z gazetek (Lidl, Biedronka, Kaufland) i przepisy z produktów w promocji.
