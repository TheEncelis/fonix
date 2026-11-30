# Fonix — smartphone marketplace for Uzbekistan

Fonix is a vertical marketplace for new and used smartphones. Official stores (B2C) and private sellers (C2C) sell from one unified account, and every listing is moderated before it is published. The UI is available in **Uzbek (default), Russian and English**.

## Quick start

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_data          # regions, catalog + brand logos, demo people, stores and listings
python manage.py runserver
```

Real smartphone photos for the demo listings are already cached in `data/demo_photos/`. They are freely licensed Wikimedia Commons images; authors and licences are shown on `/page/credits/`. To download them again run `python manage.py fetch_demo_photos --refresh`.

Open <http://127.0.0.1:8000>. Russian is at `/ru/` and English at `/en/`. The language switcher is in the header.

| Account | Password | What to try |
|---|---|---|
| `admin` | `admin12345` | Admin Studio at `/studio/` |
| `jasur_tursunov`, `elena.kim`, … | `fonix12345` | Private sellers (34 people across all regions) |
| `smartpoint_uz`, `phonelab_tashkent`, … | `fonix12345` | Verified official stores with exact map pins |
| `komil.rasulov` | `fonix12345` | Email not verified, so posting is blocked |
| `tezkor_savdo` | `fonix12345` | Banned from uploading |
| `ipoint_namangan` | `fonix12345` | Has a pending official-store application |

All demo people and stores are fictional: e-mails use `example.com` and phone numbers use the `000` block (`+998 XX 000-XX-XX`). `python manage.py seed_data --reset` deletes **every non-staff account** with its listings and recreates the demo set. Change the passwords before you deploy anywhere public.

## Environment variables (`.env`)

`RESEND_API_KEY` and `DEEPSEEK_API_KEY` are read from `.env`. No key is hard-coded. See `.env.example` for the other settings.

**Email (Resend).** The default sender is `onboarding@resend.dev`. Resend only delivers from that address to the email that owns the Resend account. To send to real users, verify a domain in Resend and set `RESEND_FROM_EMAIL=Fonix <no-reply@yourdomain>`. In `DEBUG` mode the verification link is also printed to the server console. Staff can also mark an email as verified in Admin Studio → Users.

## Features

- **Unified accounts.** Registration asks for full name, an auto-suggested username you can edit, email, a `+998` phone number and a password. You can browse straight away. Posting requires an email confirmed through Resend. Password reset also goes through Resend.
- **Guests** can browse, search and filter, and press **Bog‘lanish** on a listing to see the seller's phone number and Telegram link.
- **Moderation.** New listings start as *Pending*. A moderator can approve them or reject them with a reason. The seller sees the reason in *My listings* and can choose **Edit & Resubmit**, which puts the listing back into *Pending*. Editing an approved listing also sends it back for review. Users with an upload ban get a 403 restriction page.
- **Standard catalog.** Brands and models are picked from cascading, searchable dropdowns (Brand → Model, with an "Other" option). Search aliases in Latin and Cyrillic, plus typo tolerance, map `ayfon`, `айфон`, `iphone`, `15 pro maks`, `самсунг`, `samsumg` and similar to the right brand or model (`catalog/search.py`).
- **Photo pipeline.** JPG, PNG, WebP and iPhone HEIC uploads are converted to WebP (1600 px plus a thumbnail). EXIF data, including GPS, is removed (`core/images.py`).
- **Maps.** Leaflet and OpenStreetMap, with a local dataset of regions and districts (`data/uz_regions.json`). Private sellers show a ~500 m area circle. Official stores show an exact pin.
- **Official stores.** Applications collect the business type (YATT / MChJ), legal name, STIR (validated), director and the registration certificate. Certificates are stored outside `MEDIA_ROOT` and only staff can download them. Approved stores unlock a store page with address, map pin, working hours, website, Telegram and Instagram.
- **Wallet and TOP.** Sellers can promote a listing to TOP for 3, 7 or 14 days, paid from their wallet balance. Balances are topped up by messaging `@fonix_tech`, and staff credit the wallet in the Studio. Every balance change is recorded in the ledger.
- **Admin Studio (`/studio/`).** Moderation queue with bulk approve, reject-with-reason templates, manual TOP and mapping "Other" models to the catalog. Also: users and wallets (search, upload ban, suspension, top-ups), store verification with a certificate viewer, and a catalog manager with an alias tester. The default Django admin is not mounted.
- **AI assistant (bottom-right).** Uses DeepSeek's `deepseek-flash` with thinking disabled and the built-in `deepseek_web_search` tool for spec checks. Guests are asked to sign in and no API call is made. On a listing page, that listing's data and comparable price statistics are added to the context. Marketplace questions are parsed on the server into filters (brand/model aliases, price such as "до 8 млн" or "5 mln gacha", condition, memory, region), and only the matching **approved** listings (6 at most) go into the prompt. DeepSeek doesn't yet allow its web-search tool and function tools in the same request, so this retrieval happens on the server.

## Project layout

```
accounts/   users, auth, email verification, store verification and profile
catalog/    brands, models, regions and districts, alias search
listings/   listings, photos, favorites, search filters, promotion purchase
wallet/     wallet ledger and promotion services
studio/     custom Admin Studio
assistant/  DeepSeek shopping assistant
core/       home, legal pages, image pipeline, Resend email backend, seed and i18n commands
templates/  Django templates (Tailwind CSS + Alpine.js)
data/       uz_regions.json, phone_catalog.json
locale/     strings_*.py (uz/ru sources) and compiled .po/.mo files
```

## Translations

English is the source language. Uzbek and Russian strings are in `locale/strings_*.py`. GNU gettext isn't needed:

```bash
python manage.py compile_translations --check   # list untranslated strings
python manage.py compile_translations           # write locale/{uz,ru}/LC_MESSAGES/django.po/.mo
```

The legal pages (privacy, terms, safety) are separate templates for each language in `templates/pages/`.

## Front-end build

The compiled CSS (`static/css/app.css`) and the vendored libraries (`static/vendor/`) are already in the repo. Node is only needed if you change styles:

```bash
npm install
npm run build        # copy Alpine/Leaflet into static/vendor and build Tailwind
npm run watch:css    # rebuild CSS while you edit templates
```

The logo lives in `static/img/logo.png` (used by `templates/partials/logo.html`); the favicons are `static/img/favicon.ico`, `favicon-32.png` and `apple-touch-icon.png`.

## Tests

```bash
python manage.py test core
```

The tests cover alias search, registration and email verification, a HEIC upload, the moderation reject → resubmit → approve cycle, upload bans, wallet promotions, official-store approval with a private certificate, and the assistant's guest gating and context filtering.

## Deployment (live at <https://fonix-uz.duckdns.org>)

The site runs on an Oracle Cloud Ubuntu 24.04 VM: Nginx (HTTPS from Let's Encrypt, renewed automatically by `certbot.timer`) → Gunicorn (`fonix.service`) → Django with SQLite. Everything lives in `/srv/fonix` and runs as the `fonix` system user. The files in `deploy/` are the exact server configuration:

| File | On the server |
|---|---|
| `deploy/nginx-fonix.conf` | `/etc/nginx/sites-available/fonix` |
| `deploy/fonix.service` | `/etc/systemd/system/fonix.service` |
| `deploy/fonix-update.sh` | `/usr/local/sbin/fonix-update` |

To ship code changes (the server database and uploads are kept), run this from Git Bash:

```bash
bash deploy/deploy.sh               # code only
bash deploy/deploy.sh --with-data   # also replaces the server DB and media with the local ones (server copy is backed up first)
```

The SSH key (`*.key`) and `deploy/.admin-password` are git-ignored and never uploaded. The production `.env` exists only on the server (`/srv/fonix/app/.env`). Logs: `sudo journalctl -u fonix -f`.

## Production notes

- Set `DJANGO_DEBUG=False`, `DJANGO_SECRET_KEY` and `DJANGO_ALLOWED_HOSTS`, then run `python manage.py collectstatic`. Secure cookies, HSTS and the SSL redirect switch on automatically when `DEBUG` is off.
- Serve `media/` from the web server or a CDN. `DJANGO_SERVE_MEDIA=True` lets Django serve it, which is only meant for demos.
- SQLite is the default. The models are written so you can switch to PostgreSQL by changing `DATABASES`.
