# Stół 21 · Kasyno

Desktopowe kasyno z Blackjackiem, Blackjackiem Double Exposure, Baccaratem (Punto Banco), europejską ruletką, Crapsem, dwoma slotami (Astral Vault i The Golden Seam), pokerem Silesian Poker, grą Miny, Crash, wyścigami konnymi i Plinko. Wszystkie gry korzystają ze wspólnego salda. Aplikacja używa Tkintera i nie wymaga dodatkowych bibliotek.

## Uruchomienie

Wymagany jest Python 3 z dołączonym Tkinterem. Na Windowsie najłatwiej pobrać Pythona z python.org i zaznaczyć opcję instalacji Tcl/Tk, jeśli instalator ją pokazuje.

1. Pobierz lub sklonuj repozytorium.
2. Kliknij dwukrotnie `launch.vbs`, aby otworzyć lobby bez okna CMD. `launch.bat` także korzysta z Pythona bez konsoli. Do diagnostyki możesz uruchomić `py casino.py` w terminalu.

## Zasady

- Sześć tasowanych talii, tasowanie po wyczerpaniu buta.
- Blackjack wypłaca 3:2; zwykła wygrana 1:1; remis zwraca zakład.
- Krupier dobiera do 17 i stoi na każdym 17, także soft 17.
- Dobieranie, pas, podwojenie przy pierwszych dwóch kartach oraz split pary.
- Po splicie asów każda ręka dostaje jedną kartę i tura się kończy.
- Jest pięć pól zakładu. Każde obstawione pole rozgrywa własną rękę, po kolei; split może utworzyć do czterech rąk na jednym polu.
- Żetony stawia się przez przeciągnięcie ich na wybrane pole. Prawy klik na polu cofa ostatni żeton z tego pola i od razu zwraca go do salda; „Wyczyść” zwraca wszystkie zakłady.
- Po rundzie można postawić poprzedni układ żetonów ponownie, edytować go albo od razu rozpocząć z tymi samymi zakładami.
- Karty są rozdawane animacją, a start aplikacji pokazuje ekran ładowania.
- Pełny ekran włącza przycisk w górnym pasku lub F11; Escape go wyłącza.
- Saldo zapisuje się lokalnie i wraca przy następnym uruchomieniu. W Windowsie plik zapisu znajduje się w `%APPDATA%\BlackjackStol21\save.json`. Po wyczerpaniu budżetu przycisk „Nowa gra · 5000 zł” rozpoczyna świeżą grę.
- Początkowy budżet: 5000 zł. Gra działa lokalnie i nie używa prawdziwych pieniędzy.

## Double Exposure Blackjack

- Osobny stół blackjacka, w którym **obie karty krupiera są odkryte od samego początku rozdania**.
- Blackjack wypłaca **1:1** zamiast 3:2.
- Krupier wygrywa wszystkie remisy, z wyjątkiem remisu naturalnych blackjacków (wtedy zakład wraca jako push).
- Krupier dobiera na miękkim 17 (**H17**), a przy naturalnym blackjacku gracza na wszystkich aktywnych rękach rozliczenie następuje od razu.
- Podwojenie (Double) jest dozwolone wyłącznie na twardych 9, 10 lub 11 przy pierwszych dwóch kartach przed splitem (brak DAS).
- Split jest możliwy dla dowolnych dwóch kart tej samej wartości punktowej (np. `10 + J`, `Q + K` lub pary) do 4 rąk na jednym polu; po splicie asów każda ręka dostaje jedną kartę.
- Stół zachowuje pięć pól zakładu, przeciąganie żetonów, cofanie prawym przyciskiem, powtarzanie zakładów, pełny ekran, efekty dźwiękowe, wspólny portfel oraz własny ekran ładowania.

## Baccarat (Punto Banco)

- Klasyczny Baccarat Punto Banco rozgrywany z **8 talii** (416 kart) z automatycznym przetasowaniem po osiągnięciu karty cięcia.
- Wartości kart: As = 1, 2–9 = nominał, 10/J/Q/K = 0; punktacja ręki to cyfra jedności sumy (modulo 10).
- Natural 8 lub 9 z dwóch pierwszych kart natychmiast kończy rozdanie. W pozostałych przypadkach stosowane są oficjalne zasady dobierania trzeciej karty dla Gracza (0–5 dobiera, 6–7 stoi) i Bankiera (pełna tabela Punto Banco).
- Dostępne zakłady i wypłaty:
  - **Gracz (1:1)** — zwrot stawki przy Remisie.
  - **Bankier (0,95:1, prowizja 5% od wygranej)** — zwrot stawki przy Remisie.
  - **Remis (8:1)** — wygrywa przy równej liczbie punktów.
  - **Para Gracza / Para Bankiera (11:1)** — wygrywa, gdy dwie pierwsze karty danej strony mają tę samą figurę.
- Żetony (5–500 zł) można stawiać kliknięciem lub przeciągnięciem na wybrane pole; prawy klik cofa ostatni żeton z pola. Dostępne są też **Cofnij**, **Wyczyść**, **×2**, **Powtórz**, **Powtórz i graj**, **Turbo**, przełącznik dźwięku, podgląd **Zasad**, pełny ekran oraz zapisywana mapa wyników **Bead Plate** z oznaczeniami par.

## Craps

- Kasynowa gra kościana (Vegas Rules) z pełną animacją rzutu dwóch kości 3D: lot po paraboli, odbicie od ząbkowanej ścianki stołu z efektem uderzenia, wygasające podskoki i przesuwany krążek krupiera **OFF / ON**.
- **Come-Out Roll (OFF):** 7 lub 11 wygrywa **Pass Line** (1:1); 2 lub 3 wygrywa **Don’t Pass** (1:1); 12 to **Bar 12** (Pass przegrywa, Don’t Pass zwraca stawkę). Wynik 4, 5, 6, 8, 9 lub 10 ustala **Punkt (ON)**.
- **Faza Punktu (ON):** ponowne wyrzucenie Punktu przed 7 rozlicza **Pass Line** i **Pass Odds**; wyrzucenie 7 (**Seven Out**) rozlicza **Don’t Pass** i **Lay Odds** oraz czyści aktywne zakłady Place/Hardways.
- **Zakłady i wypłaty:**
  - **Pass Line / Don’t Pass:** 1:1 (Bar 12 przy Come-Out).
  - **Pass Odds / Lay Odds (0% przewagi kasyna):** prawdziwe kursy — Pass Odds 2:1 (4/10), 3:2 (5/9), 6:5 (6/8); Lay Odds 1:2 (4/10), 2:3 (5/9), 5:6 (6/8).
  - **Place Bets (4/10: 9:5, 5/9: 7:5, 6/8: 7:6):** nieaktywne przy Come-Out (`OFF`), przy trafieniu wypłacają zysk do portfela i zostają na stole (prawy klik zdejmuje zakład).
  - **Hardways (4/10: 7:1, 6/8: 9:1):** wygrywają na dublet, przegrywają na 7 lub układ easy.
  - **Zakłady jednorzutowe:** **Field** (1:1 dla 3/4/9/10/11, 2:1 dla 2, 3:1 dla 12), **Any 7** (4:1) i **Any Craps** (7:1 dla 2/3/12).
- Gra ma własny efekt dźwiękowy rzutu kośćmi (`audio/dice.wav`), tryb **Turbo**, historię rzutów z serią bez Seven Out, podgląd **Zasad**, pełny ekran, własny loading screen oraz bezpieczny zwrot aktywnych żetonów przy wyjściu ze stołu.

## Ruletka

- Europejska ruletka z jednym zerem i losowaniem od 0 do 36.
- Zakłady proste na liczby, splity na dwie, street na trzy i corner na cztery liczby, a także zakłady zewnętrzne: czerwone/czarne, parzyste/nieparzyste, 1–18/19–36, tuziny i kolumny.
- Wypłaty brutto: liczba 35:1, zakłady zewnętrzne 1:1, tuziny i kolumny 2:1.
- Przeciągnij żeton na liczbę, linię splitu, marker street/corner lub pole zakładu zewnętrznego, a potem zakręć kołem. Prawy klik w to samo miejsce cofa ostatni żeton danego zakładu.
- Po obrocie można powtórzyć poprzedni układ żetonów i od razu zagrać albo przygotować go ponownie do edycji.
- Panel przy kole pokazuje 18 ostatnich wyników z wyróżnieniem najnowszego; historia zapisuje się i wraca po ponownym otwarciu ruletki.
- Lokalne efekty dźwiękowe odtwarzają rozdanie, żetony, obrót koła, kulkę i wygraną.

## Slot: Astral Vault

- Pięć bębnów, trzy rzędy, 10 linii wypłat. Stawka na spin wybierana strzałkami spośród 0,10–100 zł. Slot korzysta ze wspólnego salda lobby.
- Wild zastępuje zwykłe symbole. Wypłata za linię skaluje się z 1/10 wybranego betu; podniesiona tabela wypłat daje średni zwrot głównej gry wraz z naturalnymi bonusami w okolicy 94% w symulacji.
- 3/4/5 scatterów przyznaje 8/12/20 darmowych spinów z mnożnikiem ×2. Trzy lub więcej scatterów podczas bonusu dodają 5 spinów, do limitu 30.
- Bonus Buy kosztuje 12× wybranego betu i przyznaje 8 darmowych spinów ×2. Wygrane bonusowe są sumowane na osobnym liczniku i trafiają do salda po zakończeniu feature.
- Przy wygranej podczas free spina animowana linia przebiega przez trafione symbole, a licznik pokazuje kwotę właśnie dodaną do puli bonusu.
- Po bonusie wyświetla się animacja łącznej wygranej. Progi tej gry: MINI 5×, BIG 20×, MEGA 35×, SUPER MEGA 50× stawki bonusu.
- Dostępny jest Auto ×10, Stop i paytable.

## Slot: The Golden Seam

- Nowa, osobna gra w lobby: plansza 6 × 5 i 15 625 Ways to Win, z niezależnym losowaniem dla sześciu bębnów.
- 11 płatnych symboli, WILD zastępujący zwykłe symbole, Scatter uruchamiający Golden Forge oraz kaskady do pięciu dodatkowych rozliczeń.
- Golden Forge: 10–24 darmowe spiny i startowy mnożnik ×2–×5 zależnie od Scatterów. Runy +1/+2/+3 podnoszą mnożnik przed pierwszą wypłatą spinu; zwycięskie kaskady podnoszą go o +1, do ×20. Retrigger: +5/+8/+12, do 40 łącznie przyznanych spinów.
- Standard Bonus kosztuje 80× stawki i startuje z 10 spinami ×2; Super Bonus kosztuje 180× i startuje z 15 spinami ×4. Zakup wymaga potwierdzenia.
- Każdy bonus ma osobny licznik puli. Pula trafia do wspólnego salda raz, po podsumowaniu; wynik spinu jest zapisywany przed animacją, więc można go bezpiecznie wznowić po zamknięciu aplikacji.
- Są AUTO ×10/25/50, STOP, TURBO, suwak prędkości animacji, ograniczenie animacji, auto darmowych spinów, ustawienia dźwięku, paytable, statystyki sesji i pełny ekran.
- Progi wygranych: ×5, ×20, ×50, ×100 i ×250; limit wypłaty: 5000× stawki bazowej.
- Saldo jest wspólne z lobby. Bonus Buy zwiększa w statystykach sesji także sumę postawioną, więc wyświetlane RTP uwzględnia jego koszt.
- Efekty korzystają z lokalnych plików audio kasyna. Suwak muzyki pozostaje wyłączony, dopóki w `audio/` nie będzie pliku `golden_seam_ambient.wav`.

## Poker: Silesian Poker

- No-limit Texas Hold’em dla 2–8 graczy. Host uruchamia lokalny serwer pokoju i dołącza do niego jako zwykły gracz przez klienta używanego także przez pozostałych uczestników.
- Host ustawia blindy, minimalny i maksymalny buy-in w BB, liczbę miejsc, prywatny kod oraz limit czasu ruchu. Każdy stack i zakład są liczone w groszach; buy-in jest pobierany ze wspólnego salda w lobby.
- Silnik obsługuje Button, blindy heads-up, pre-flop/flop/turn/river, fold/check/call/bet/raise/all-in, krótkie all-in, pule boczne, niepokryte nadwyżki i najlepszy układ z siedmiu kart.
- Po zakończeniu rozdania można zrobić rebuy ze wspólnego portfela albo odebrać stack. Cash-out ma lokalny identyfikator transakcji, a karty przeciwników są ukrywane do showdownu.
- Pokój łączy się bezpośrednio po TCP, bez dodatkowych bibliotek. Gra przez Internet wymaga osiągalnego adresu hosta i przekierowania portu TCP na jego routerze; kod zaproszenia sam nie omija NAT-u.
- W tej wersji nie ma działającego centralnego katalogu publicznych pokojów, signalingu WebRTC ani serwera STUN/TURN. Nie jest to więc automatyczne połączenie internetowe dla graczy za NAT-em. Pokój LAN i bezpośredni host z przekierowanym portem są dostępne; połączenie pomiędzy różnymi sieciami nie zostało zweryfikowane.
- Reconnect działa, kiedy proces hosta nadal działa. Po awarii lub zamknięciu aplikacji hosta nie ma jeszcze odtwarzania pokoju z dysku ani migracji hosta; aktywne stacki innych komputerów mogą pozostać niedostępne.
- Poker nie dodaje muzyki ani czatu.

## Miny

- Klasyczna plansza 5 × 5. Przed rundą wybierasz stawkę i od 1 do 24 min; START albo kliknięcie pierwszego pola rozpoczyna rundę, a miny są losowane bez zwracania.
- Bezpieczny kryształ podnosi mnożnik. Po dowolnym bezpiecznym polu możesz wypłacić stawkę pomnożoną przez aktualny mnożnik; mina albo poddanie rundy oznacza utratę stawki.
- Panel pokazuje następne mnożniki i wypłaty łącznie ze stawką. Więcej min oznacza większy mnożnik za bezpieczne pole. Mnożnik to `RTP / prawdopodobieństwo dotychczasowych bezpiecznych wyborów`; gra ma jawnie ustawione RTP 97%, a wypłata jest zaokrąglana do grosza. Wartość RTP jest parametrem tej wersji, nie uniwersalną regułą wszystkich gier Mines.
- Ustawienia obejmują dowolną stawkę z presetami, liczbę min, opcjonalny auto cash-out po wybranej liczbie kryształów i efekty dźwiękowe. Gra ma animowany ekran wejścia oraz centrowany układ z przewijaniem na niższych ekranach. Saldo, ustawienia i statystyki sesji zapisują się w tym samym portfelu kasyna.

## Crash

- Rundy ruszają automatycznie. Przed każdą jest pięciosekundowe okno na zakład; możesz postawić albo oglądać rundę bez stawki. Zakład można anulować przed startem.
- Mnożnik startuje od 1,00× i rośnie po wykresie. Wypłać przed punktem crasha, żeby dostać stawkę pomnożoną przez mnożnik; po wypłacie wykres leci dalej i pokazuje końcowy punkt crasha.
- Opcjonalny auto cash-out zamyka zakład przy wskazanym mnożniku. W trakcie krótkiego odliczania zakład można anulować i odzyskać środki.
- Historia pokazuje ostatnie crash pointy, także po wypłacie gracza. Wyniki rund są niezależne; poprzednie crash pointy nie zmieniają kolejnego losowania. Wersja lokalna ma ustawione RTP 97%.
- Gra ma animowany neonowy wykres, przycisk Turbo ×6, licznik mnożnika, podsumowanie sesji i osobny loading screen. Saldo, ustawienia i historia korzystają ze wspólnego portfela kasyna.

## Wyścigi konne

- Każdy wyścig ma sześć koni o losowej formie i stałych kursach dziesiętnych. Kurs zawiera zwrot stawki; przykładowo kurs 4,00× przy zakładzie 2 zł daje 8 zł łącznej wypłaty.
- Przed startem otwiera się dziesięciosekundowe okno zakładów. Możesz postawić dowolną kwotę na jednego lub kilka koni, także powtarzać zakład na tego samego konia. Są to osobne zakłady typu „zwycięzca”; wypłaca tylko zwycięski koń.
- Kurs zakładu jest blokowany w chwili postawienia. Prawy klik na koniu cofa ostatni zakład na niego, a przyciskiem można cofnąć ostatni bilet lub zwrócić wszystkie środki przed startem.
- Po zamknięciu zakładów konie ścigają się w animowanym wyścigu. Gra automatycznie otwiera kolejne okno zakładów, a historia zachowuje ostatnie wyniki.
- Kursy wynikają z wylosowanych szans koni przy założeniu RTP 95%; wyścig losuje kolejność zgodnie z tymi szansami. Saldo, ustawienia i wyniki są zapisane we wspólnym portfelu.

## Plinko

- Wybierz 8–16 rzędów; liczba kieszeni na dole zawsze wynosi o jeden więcej niż liczba rzędów. Wybierz poziom ryzyka niski, średni albo wysoki, wpisz stawkę i zrzuć kulkę.
- Kulka przechodzi przez piramidę kołków. Każdy krok losuje niezależny ruch w lewo albo w prawo; kieszeń wynika z liczby ruchów w prawo. Plansza podaje mnożnik i prawdopodobieństwo dla każdej kieszeni, a wynik jest podświetlany po lądowaniu.
- Rozkład trafień jest dwumianowy: przy `n` rzędach prawdopodobieństwo kieszeni `k` to `C(n,k) / 2ⁿ`. Mnożniki są symetryczne i kształtowane poziomem ryzyka; obliczenia są normalizowane do teoretycznego RTP 97% przed zaokrągleniem wypłaty do grosza. Wyższe ryzyko mocniej przesuwa potencjalną wypłatę na skraje planszy.
- Przycisk pozostaje aktywny podczas spadania kulek, więc możesz puszczać kolejne bez czekania. Jednocześnie może lecieć do 250 kulek; stawka jest pobierana osobno przy każdym zrzucie, a każda wypłata rozlicza się niezależnie. Dostępne są opcjonalne Turbo, dźwięk, statystyki sesji i historia ostatnich wyników. Saldo, ustawienia oraz historia zapisują się we wspólnym portfelu kasyna.

### Matematyka i testy

Silnik gry znajduje się w `golden_seam/engine.py`, rozkłady symboli i wypłat w `golden_seam/config.py`, a deterministyczny symulator w `golden_seam/simulator.py`.

```powershell
py -m unittest discover -s tests -p 'test_golden_seam*.py' -v
py -m golden_seam.simulator --spins 1000000 --buy-count 10000 --seed 90821
```

Raport symulatora osobno podaje RTP gry podstawowej oraz obu zakupów bonusu. Do testów można przekazać stały seed.

Kalibracja seedem `90821` (1 000 000 spinów podstawowych oraz po 10 000 zakupów każdego wariantu): gra podstawowa zwróciła **96,08% RTP**, Standard Bonus **90,21%**, a Super Bonus **93,47%**. Średnia pula naturalnego bonusu wyniosła 78,94× stawki, średnia długość 10,68 spinów, a średni mnożnik końcowy ×12,68. To wynik konkretnej symulacji, nie gwarancja dla pojedynczej rozgrywki.

## Pliki

- `blackjack.py` — klasyczny Blackjack i wspólna logika stołu.
- `double_exposure.py` — Blackjack Double Exposure (obie karty krupiera odkryte, BJ 1:1, H17, remis dla krupiera).
- `baccarat.py` — Baccarat (Punto Banco) z tabelą 3. karty, zakładami na pary i mapą wyników Bead Plate.
- `craps.py` — Craps (Vegas Rules) z animacją 3D rzucanych kości, krążkiem ON/OFF, Free Odds, Place, Field i Hardways.
- `casino.py` — lobby kasyna i ruletka.
- `slots.py` — Astral Vault.
- `mines.py` — plansza Miny, kalkulacja mnożników i interfejs gry.
- `crash.py` — Crash, wykres, zakłady, cash-out i historia rund.
- `horse_racing.py` — padok, kursy stałe, bilety i animowany wyścig.
- `plinko.py` — piramida kołków, RTP i mnożniki Plinko oraz animowany zrzut kulki.
- `golden_seam/` — silnik, konfiguracja, symulator, audio i interfejs The Golden Seam.
- `poker/` — silnik Texas Hold’em, bezpośredni serwer hosta, klient TCP i interfejs pokoju.
- `audio_effects.py`, `generate_sfx.py`, `audio/` — odtwarzanie i generowanie efektów dźwiękowych.
- `launch.vbs` — uruchamianie bez widocznego CMD.
- `launch.bat` — alternatywny launcher Windows bez konsoli aplikacji.
