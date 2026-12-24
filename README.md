# AstralCode – video dei post Instagram

Repository **pubblico** che contiene solo i video pubblicati su @astralcode.it.
Instagram scarica ogni video da qui al momento della pubblicazione.
Nessun token o segreto va mai messo in questo repository.

- `scripts/make_reel.py` – genera un Reel verticale 1080x1920 (H.264 + AAC, ~13 s) da un file JSON.
- `posts/` – testo di ogni post (JSON), uno al giorno.
- `videos/` – i video generati.
- `fonts/` – font Inter (SIL Open Font License, vedi `fonts/LICENSE-Inter.txt`).

Uso: `python3 scripts/make_reel.py posts/2026-12-24.json videos/2026-12-24.mp4`
