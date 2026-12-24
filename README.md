# AstralCode – video dei post Instagram

Repository **pubblico** che contiene solo i video pubblicati su @astralcode.it.
Instagram scarica ogni video da qui al momento della pubblicazione.
Nessun token o segreto va mai messo in questo repository.

- `scripts/make_reel.py` – genera un Reel verticale 1080x1920 (H.264 + AAC, 15 s) nello stile dei post del feed
  (sfondo blu notte, titoli Space Grotesk con accento oro, card arrotondate). Le chiavi del JSON sono descritte in cima allo script.
- `posts/` – testo e caption di ogni post (JSON), uno al giorno.
- `videos/` – i video generati.
- `fonts/` – Space Grotesk e Inter (SIL Open Font License, vedi i file LICENSE).

Uso: `python3 scripts/make_reel.py posts/AAAA-MM-GG.json videos/AAAA-MM-GG.mp4`
