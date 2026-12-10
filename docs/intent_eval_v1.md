# Intent parser evaluation

25 hand-labelled sentences (`backend/eval/intent_cases.json`), run on 2026-12-10 on an RTX 3050 6 GB laptop GPU via Ollama.

| Model | Valid JSON | Persona | Mode | Time | Essentials F1 | Key factors ≥2 | **Overall** | Median s | p90 s |
|---|---|---|---|---|---|---|---|---|---|
| keywords only (no LLM) | 100% | 96% | 65% | 22% | 49% | 84% | **66%** | 0.0 | 0.0 |
| qwen3:4b | 100% | 76% | 100% | 100% | 60% | 95% | **84%** | 4.2 | 4.4 |

## Mistakes: keywords only (no LLM)

| # | Sentence | Wrong | Model said |
|---|---|---|---|
| 2 | Zomato delivery partner on a bike, late night shifts af | time, essentials_f1 | delivery_rider, two_wheeler, night, ['fuel', 'repair'] |
| 4 | Blinkit rider, mostly evenings, I need ATMs and food st | time, essentials_f1 | delivery_rider, two_wheeler, night, ['fuel', 'repair'] |
| 6 | Hostel student, I cycle to campus early morning, want a | mode, time, essentials_f1 | student, walking, evening, ['food'] |
| 7 | I'm a girl taking the bus home from college in the even | essentials_f1 | student, walking, evening, ['food'] |
| 8 | Studying at Christ University, walking to the metro at  | time, essentials_f1 | student, walking, evening, ['food'] |
| 9 | First time in Bangalore, want to walk to my hotel, need | essentials_f1 | tourist, walking, evening, ['atm', 'medical', 'police'] |
| 10 | Tourist here for a week, exploring MG Road at night on  | time, essentials_f1 | tourist, walking, evening, ['atm', 'medical', 'police'] |
| 11 | Visiting from Delhi, taking a cab to the airport early  | mode, time, essentials_f1 | tourist, walking, evening, ['atm', 'medical', 'police'] |
| 12 | Travelling with my elderly parents near Lalbagh, we nee | essentials_f1 | tourist, walking, evening, ['atm', 'medical', 'police'] |
| 14 | Electric car owner, driving to Whitefield tonight, char | time | ev_driver, driving, unspecified, ['ev_charging'] |
| 15 | I have an Ather electric scooter, need charging points  | mode, essentials_f1 | ev_driver, driving, unspecified, ['ev_charging'] |
| 16 | I don't need petrol, I drive an EV. Just want well lit  | persona, time | general, driving, unspecified, [] |
| 18 | Driving home from office around 11 pm, I prefer main ro | time | general, driving, unspecified, [] |
| 19 | Cab driver doing night shifts, need petrol pumps and pl | time, essentials_f1, high_factors | general, driving, unspecified, [] |
| 20 | Morning jog at 6 am around Indiranagar, want lit street | mode, time, essentials_f1 | general, driving, unspecified, [] |
| 21 | Cycling to work in Koramangala, need bike repair shops  | mode, essentials_f1, high_factors | general, driving, unspecified, [] |
| 22 | Walking alone at night after a late shift, need police  | mode, time, essentials_f1 | general, driving, unspecified, [] |
| 23 | Mujhe raat mein ghar jaana hai scooty pe, raste mein li | mode, time | general, driving, unspecified, [] |
| 24 | Need to get to the hospital quickly, I'm driving | essentials_f1, high_factors | general, driving, unspecified, [] |
| 25 | Late night after 2 am on my bike, I need ATMs and an op | mode, time, essentials_f1, high_factors | general, driving, unspecified, [] |

## Mistakes: qwen3:4b

| # | Sentence | Wrong | Model said |
|---|---|---|---|
| 3 | raat ko delivery karta hoon bike pe, petrol pump aur pu | essentials_f1 | delivery_rider, two_wheeler, night, [] |
| 4 | Blinkit rider, mostly evenings, I need ATMs and food st | essentials_f1 | delivery_rider, two_wheeler, evening, [] |
| 6 | Hostel student, I cycle to campus early morning, want a | essentials_f1 | student, cycling, morning, [] |
| 11 | Visiting from Delhi, taking a cab to the airport early  | persona | general, driving, morning, [] |
| 12 | Travelling with my elderly parents near Lalbagh, we nee | essentials_f1 | general, walking, unspecified, [] |
| 14 | Electric car owner, driving to Whitefield tonight, char | essentials_f1 | ev_driver, driving, night, [] |
| 15 | I have an Ather electric scooter, need charging points  | essentials_f1 | ev_driver, two_wheeler, unspecified, [] |
| 19 | Cab driver doing night shifts, need petrol pumps and pl | persona | ev_driver, driving, night, ['food', 'fuel'] |
| 20 | Morning jog at 6 am around Indiranagar, want lit street | persona, essentials_f1 | student, walking, morning, [] |
| 21 | Cycling to work in Koramangala, need bike repair shops  | persona, essentials_f1 | student, cycling, unspecified, [] |
| 22 | Walking alone at night after a late shift, need police  | persona, essentials_f1 | student, walking, night, [] |
| 23 | Mujhe raat mein ghar jaana hai scooty pe, raste mein li | persona | delivery_rider, two_wheeler, night, [] |
| 24 | Need to get to the hospital quickly, I'm driving | essentials_f1, high_factors | general, driving, unspecified, [] |
