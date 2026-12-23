// "Jak używać": krótki przewodnik po najważniejszych funkcjach i miejscach, gdzie je znaleźć.
// Sam tekst - bez wywołań API, więc działa też bez internetu.

const SECTIONS: { icon: string; title: string; items: string[] }[] = [
  {
    icon: "➕",
    title: "Dodaj",
    items: [
      "Wklej link do strony z przepisem albo do filmu (TikTok, YouTube, Instagram) – AI odczyta przepis, przetłumaczy go na polski i przeliczy miary na gramy i mililitry.",
      "Możesz też wkleić sam tekst przepisu albo dodać zdjęcia czy screeny (np. z książki).",
      "Jeśli link jest już w bazie (nawet zapisany inaczej), aplikacja to powie i pokaże przepis.",
    ],
  },
  {
    icon: "🏷️",
    title: "Promocje",
    items: [
      "Więcej → Promocje: jedzenie, pieluchy i środki czystości w promocji z gazetek Lidla, Biedronki i Kauflandu, pogrupowane na sklepy. Przyciski sklepów i grup (🍎 / 👶 / 🧽) chowają je na liście. Produkty są w działach jak w sklepie, największe rabaty na górze; zdjęcie to wycinek z gazetki (gdy AI przeczytało stronę), inaczej ikonka działu. Wybrane sklepy i dział aplikacja pamięta. Stuknij produkt → „⭐ Ulubione”, a takie rzeczy (każdej marki) będą na górze listy. Stuknij produkt, żeby dodać go do listy zakupów.",
      "Aplikacja sama sprawdza nowe gazetki co 12 godzin, a AI czyta tylko te, których jeszcze nie było. Nocą (1:00–6:00) czyta też obrazki stron głównych gazetek, do 150 stron na noc, żeby uzupełnić ceny i zdjęcia produktów. Sklepy zmienisz w opcjach dodatku (promo_stores).",
      "W „Co ugotuję?” sekcja „Z promocji” pokazuje Twoje przepisy ze składnikami w promocji, a „✨ Nowe pomysły z promocji” prosi AI o 3 nowe obiady.",
      "Przy składnikach przepisu i na liście zakupów plakietka 🏷️ pokazuje, gdzie produkt jest teraz taniej.",
    ],
  },
  {
    icon: "📖",
    title: "Przepisy",
    items: [
      "W przepisie rozsuń lub zsuń dwa palce, żeby powiększyć albo pomniejszyć treść - aplikacja zapamięta tę wielkość.",
      "Szukaj po nazwie, składniku, opisie, krokach albo notatkach – „zurawina” znajdzie też „żurawinę”.",
      "„Filtry” obok wyszukiwania: kategorie, ❤️ ulubione, „⏱️ do 30 min”, sortowanie i przepisy z wybranymi składnikami.",
      "W przepisie: +/− zmienia liczbę porcji, a stuknięcie w samą liczbę przelicza na inną formę (np. tortownica 24 cm zamiast 26). Stuknięcie w składnik go odhacza, a przytrzymanie podpowiada zamiennik.",
      "❤️ dodaje przepis do ulubionych, a ⋯ obok niego to edycja, zaplanowanie, dodanie do zakupów, udostępnienie (tekst albo obrazek), wariant od AI (np. wege), zdjęcie, kalorie.",
      "„✅ Ugotowane” zapisuje gotowanie w dzienniku – z oceną, notatką i zdjęciem. Zużyte produkty znikają przy tym z „W domu”; te, które zostały, odznacz na liście.",
      "⋯ → Zdjęcie: zdjęcie z telefonu albo „🔍 Znajdź w internecie”. Gdy żadne z propozycji nie pasuje, „🔄 Pokaż inne” szuka kolejnych, a „📷 Własne zdjęcie” wgrywa Twoje.",
      "W edycji „+ Sekcja” dzieli składniki i kroki na części (np. „Omlet”, „Krem”), a „✨ Podziel na sekcje (AI)” robi to za Ciebie. Kolejność zmienisz, przeciągając za numer kroku albo ⠿.",
      "Ustawienia → Porządki → „🧩 Podziel przepisy na sekcje” przechodzi po kolei przez stare przepisy: obok siebie jest przepis teraz i propozycja AI, do wyboru Pomiń albo Akceptuj.",
    ],
  },
  {
    icon: "👨‍🍳",
    title: "Tryb gotowania",
    items: [
      "Pomarańczowy przycisk „👨‍🍳 Gotuj” w prawym dolnym rogu przepisu: duża czcionka, jeden krok na ekranie, pasek postępu kroków.",
      "Przy każdym kroku widać składniki, których potrzebuje.",
      "„10 min” w kroku to przycisk minutnika. W ostatniej minucie minutnik robi się żółty, po czasie czerwony; „+1” dodaje minutę. Gdy minutnik się skończy, przyjdzie też powiadomienie z Home Assistant.",
      "🔊 czyta krok na głos. Ekran nie gaśnie, a aplikacja pamięta, na którym kroku skończyłeś.",
    ],
  },
  {
    icon: "💬",
    title: "Czat",
    items: [
      "Zapytaj, np. „mam ochotę na coś ostrego bez ryżu” – czat poleci Twoje przepisy albo wymyśli nowy, który zapiszesz jednym stuknięciem.",
      "Czat zna promocje z gazetek: napisz np. „obiad z mięsa z promocji z Kauflandu”.",
    ],
  },
  {
    icon: "🛒",
    title: "Zakupy",
    items: [
      "Na górze przełącznik: „Do kupienia” to lista zakupów, „W domu” to to, co masz teraz w domu (spiżarnia i lodówka).",
      "Lista jest ułożona według działów w sklepie i działa bez internetu. Przesuń pozycję w lewo, żeby ją usunąć (z możliwością cofnięcia).",
      "Kilka rzeczy naraz: wpisz je po przecinku („mleko, chleb, masło”) albo wklej listę, każdą w osobnej linii.",
      "Stuknięcie odhacza pozycję: kupione jedzenie od razu trafia do „W domu” (chemia i rzeczy dla domu – nie). „Cofnij” albo ponowne stuknięcie je stamtąd zabiera.",
      "Dopisanie czegoś do listy (ręcznie, z promocji albo w Home Assistant) znaczy, że tego nie masz – produkt znika z „W domu”. Z przepisu do listy trafia tylko to, czego nie masz, a „Zawsze w domu” (sól, olej…) jest pomijane.",
      "Ten sam produkt pod inną nazwą („Kurczak piersi” i „Pierś z kurczaka”, „pomidory” i „2 kg pomidorów”) się nie dubluje: przy wpisywaniu zobaczysz „Już jest na liście”, a „Dodaj” nic nie doda (kupione wcześniej wróci na listę). Gdy chcesz mieć obie pozycje – „Dodaj osobno”. Dwie podobne pozycje, które już są na liście, łączy „Połącz”.",
      "„Usuń kupione” (przy kupionych) czyści odhaczone, a „⋯” → „Wyczyść listę” usuwa wszystko – oba można cofnąć.",
      "Listę można wysłać do Home Assistant; odhaczone tam też trafia do „W domu”.",
    ],
  },
  {
    icon: "🏠",
    title: "W domu (Zakupy → W domu)",
    items: [
      "Produkty są w działach jak w sklepie, a te z bliskim terminem – na górze w „⏰ Zużyj najpierw”.",
      "Stuknij produkt, żeby ustawić, do kiedy go zużyć, albo „Kończy się – dopisz do zakupów”. Przesuń w lewo, gdy się skończy („Zużyte”, z możliwością cofnięcia).",
      "Coś kupione bez listy dopiszesz w polu na górze. „🥕 Co z tego ugotuję?” pokazuje przepisy z tego, co masz.",
      "🧂 Zawsze w domu (na dole): produkty, które się nie kończą – sól, olej, cukier. Nigdy nie są „brak” i nie trafiają na listę zakupów. Dodasz je kafelkiem „＋ dodaj” albo stukając produkt z listy i wybierając „🧂 Zawsze w domu”; ✕ usuwa. Tę listę zmienia właściciel aplikacji i jest wspólna dla kont.",
      "„W domu” działa w całej aplikacji: składnik, którego nie masz, ma w przepisie znacznik „brak”, „Co ugotuję?” szuka przepisów z tego, co masz, a czat i plan od AI biorą to pod uwagę.",
      "📷 Dodaj z paragonu (włączasz w Ustawieniach → W domu): zrób zdjęcie paragonu (długi – w 2–3 częściach). AI odczyta produkty, wagę i podpowie termin. Przed dodaniem sprawdzasz listę: odznacz zbędne, popraw nazwy – aplikacja zapamięta poprawki na następny paragon z tego sklepu. Zdjęcie nie jest zapisywane.",
      "Każde konto ma swoje „W domu”, a paragony włącza się osobno na każdym koncie.",
    ],
  },
  {
    icon: "🗓️",
    title: "Plan (pod „Więcej”)",
    items: [
      "Przepisy na każdy dzień tygodnia: stuknij dzień (albo „+”), żeby dodać przepis; „N por.” ustawia, na ile osób gotujesz.",
      "Tydzień zaczyna się od dziś – minione dni są zwinięte w „Wcześniej w tym tygodniu”.",
      "„✨ Zaplanuj z AI” układa tydzień z Twoich przepisów, a „🛒 Składniki z tygodnia” robi z niego listę zakupów.",
      "Plan i przepisy na najbliższe 7 dni telefon trzyma w pamięci – otworzysz je bez internetu.",
    ],
  },
  {
    icon: "🥕",
    title: "Co ugotuję? (pod „Więcej”)",
    items: [
      "Przepisy z tego, co masz w domu. „Może brakować” pozwala dopuścić 1–3 brakujące składniki.",
      "Przepisy, które zużyją produkty z krótkim terminem, są na górze („Zużyj najpierw”). Produkty zmienisz linkiem „Zmień” (Zakupy → W domu).",
    ],
  },
  {
    icon: "⚙️",
    title: "Ustawienia (pod „Więcej”)",
    items: [
      "Wygląd: wielkość tytułów, tekstu, składników i zakupów, małych napisów, trybu gotowania, minutnika, kółek i odstępów – każda osobno, co 5% (przycisk „Przywróć domyślne” cofa wszystko).",
      "Promocje: przełącznik „Ceny z gazetek przy składnikach” chowa plakietki 🏷️ w przepisach i na liście zakupów.",
      "W domu: przełącznik „Dodawanie z paragonu” (domyślnie wyłączony, osobno dla każdego konta; do 10 paragonów dziennie).",
      "Kopia zapasowa i przywracanie, porządki w składnikach i kategoriach.",
      "Adres kalendarza z planem posiłków – do Home Assistant, Google albo iPhone'a.",
    ],
  },
  {
    icon: "🏠",
    title: "Home Assistant",
    items: [
      "Lista zakupów w HA, czujniki „Dziś na obiad” i „Do kupienia”, powiadomienia z minutników i plan posiłków w kalendarzu HA.",
      "O 20:00 właściciel aplikacji dostaje przypomnienie, gdy przepis z planu na jutro trzeba zacząć wieczorem (wyłącznik: Ustawienia → Informacje).",
    ],
  },
  {
    icon: "📶",
    title: "Bez internetu",
    items: [
      "Ikona z ekranu początkowego otwiera się także bez sieci – z przepisami, które ostatnio oglądałeś, i z planem na tydzień.",
      "Żeby dodawać i zapisywać zmiany, potrzebny jest internet i włączony Tailscale.",
      "Podczas aktualizacji dodatku albo restartu Home Assistanta zobaczysz smoka mieszającego w kotle („Smok warzy nową miksturę”) – aplikacja sama się odświeży, gdy serwer wróci. „Pracuj bez połączenia” pozwala w tym czasie korzystać z listy zakupów i zapisanych przepisów.",
    ],
  },
];

export default function HelpPage() {
  return (
    <>
      <header className="topbar">
        <h1>Jak używać</h1>
      </header>
      <p className="muted small">Stuknij temat, żeby go rozwinąć.</p>
      {/* Same tytuły na start w jednej zwartej karcie (jak lista w Ustawieniach) -
          wszystkie tematy mieszczą się na jednym ekranie, treść rozwija się po stuknięciu */}
      <div className="box help-group">
        {SECTIONS.map((section) => (
          <details key={section.title} className="help-section">
            <summary>
              <span className="help-icon">{section.icon}</span> {section.title}
            </summary>
            <ul className="help-list">
              {section.items.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </details>
        ))}
      </div>
    </>
  );
}
