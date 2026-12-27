# Database

PostgreSQL 16 holds all durable data. The application reaches it through SQLAlchemy 2.0 (async) and asyncpg. Alembic manages the table structure.

The first migration creates the catalogue. Later ones add accounts, orders, conversations, groups and switches. [README.md](../README.md) shows how to load the dataset.

## Setup

All commands are for PowerShell, from the project root unless stated otherwise.

```powershell
# 1. Install dependencies into backend\.venv, keeping anything else installed there
cd backend
uv sync --inexact
cd ..

# 2. Create .env with a random local password (never overwrites an existing file)
python scripts/create_env.py

# 3. Start PostgreSQL and wait until it is healthy
docker compose up -d --wait postgres

# 4. Create the tables
cd backend
uv run alembic upgrade head

# 5. Start the backend
uv run python -m app
```

To run everything in Docker instead, replace steps 4 and 5 with these commands from the project root:

```powershell
docker compose run --rm --build backend alembic upgrade head
docker compose up -d --build --wait
```

### Which hostname to use

| Where the client runs | Host | Port |
| --- | --- | --- |
| On your machine (local backend, DBeaver, tests) | `127.0.0.1` | 15432, or `POSTGRES_PORT` |
| In a Compose container | `postgres` | 5432 |

Inside a container, `localhost` means that container, not your machine. Compose therefore gives the backend container its own `DATABASE_URL`.

### Stopping

`docker compose down` removes the containers but keeps the data. **`docker compose down -v` permanently deletes the database.**

The password is applied only when the volume is first created. Changing it in `.env` later does not change it in PostgreSQL.

## Tables

```mermaid
erDiagram
    cities ||--o{ restaurants : contains
    restaurants ||--o{ dishes : serves
    dishes ||--o{ dish_allergens : has
    allergens ||--o{ dish_allergens : "appears in"

    cities {
        uuid id PK
        varchar name
        varchar normalized_name "computed"
        varchar state
        varchar country_code
        numeric latitude
        numeric longitude
        varchar timezone
        boolean is_active
    }
    restaurants {
        uuid id PK
        varchar source_system UK
        varchar external_id UK
        uuid city_id FK
        varchar name
        varchar cuisine
        text description "untrusted"
        numeric latitude
        numeric longitude
        numeric rating
        varchar operating_hours_raw
        boolean is_open
        boolean is_active
        smallint price_band
        integer catalogue_version
    }
    dishes {
        uuid id PK
        varchar source_system UK
        varchar external_id UK
        uuid restaurant_id FK
        varchar name
        varchar dietary_class
        boolean is_jain_friendly
        smallint spice_level
        integer price_minor "paise"
        varchar currency_code
        smallint preparation_minutes
        numeric rating
        boolean is_available
        boolean is_active
        boolean allergen_info_complete
        integer catalogue_version
    }
    allergens {
        uuid id PK
        varchar code UK
        varchar display_name
    }
    dish_allergens {
        uuid dish_id PK, FK
        uuid allergen_id PK, FK
    }
```

`source_system` and `external_id` are unique together, not separately. Every table except `dish_allergens` also has `created_at`, and `cities`, `restaurants` and `dishes` have `updated_at`.

| Table | Purpose |
| --- | --- |
| `cities` | Where the service operates |
| `restaurants` | Restaurants, each in one city |
| `dishes` | Menu items, each from one restaurant |
| `allergens` | Known allergen types |
| `dish_allergens` | Which dish contains which allergen |

These hold everything else. Their models are in `backend/app/models/`.

| Tables | Purpose |
| --- | --- |
| Users, profiles | Accounts, diet, allergies and tastes |
| Carts, confirmations | The current cart, and hashed one-time confirmations |
| Orders, their items and history | What was ordered, at the price of that moment |
| `outbox_events` | The next step of each simulated delivery |
| Conversations, `messages` | Chat history, with model use and cost |
| Groups, their members | Who shares a host's cart |
| Switches | Parts the operator has turned off. No row means on |

### Meanings that matter

- **`is_open` / `is_available`:** can it be ordered right now? Neither has a default, so the value must be stated.
- **`is_active`:** is it still in the catalogue? Set it to false instead of deleting the row.
- **`price_minor`:** the price in paise. ₹343 is stored as `34300`, which avoids decimal rounding errors.
- **`allergen_info_complete`:** defaults to false.

| `allergen_info_complete` | Linked allergens | Meaning |
| --- | --- | --- |
| false | none | **Unknown.** Must not be treated as safe |
| false | some | Contains at least these |
| true | none | The source lists no allergens |
| true | some | The source's full list |

## Rules enforced by the database

These hold for every writer, including scripts and database tools.

| Rule | Applies to |
| --- | --- |
| Unique source system and external ID | restaurants, dishes |
| Unique country, state and normalized name | cities |
| Latitude from -90 to 90, longitude from -180 to 180 | cities, restaurants |
| Rating from 0 to 5, or empty when unrated | restaurants, dishes |
| Price band from 1 to 4 | restaurants |
| Price and preparation time not negative | dishes |
| Spice level from 0 (not spicy) to 5 | dishes |
| Diet is `veg`, `egg` or `nonveg` | dishes |
| A Jain-friendly dish must be `veg` | dishes |
| Catalogue version above 0 | restaurants, dishes |
| Names not blank | cities, restaurants, dishes |
| Allergen codes in lowercase, such as `tree_nut` | allergens |
| Each allergen linked once per dish | dish_allergens |
| Rows still in use cannot be deleted | all foreign keys |

The database does not check that `timezone` is a real IANA name. Code that adds cities must do that. `updated_at` is refreshed by SQLAlchemy, so manual SQL updates must set it.

## Growing the catalogue

New cities, restaurants, dishes and allergen types are ordinary rows. They need no code change, migration or deployment. The automated tests add a new city, restaurant, dish and allergen to prove this. Adding a new *diet class* does need a migration, because safety rules depend on those values.

When an update changes something a customer relied on, such as price, availability or allergens, the updating service must increase `catalogue_version` in the same transaction. An order confirmation records the versions the customer saw. If they have changed by the time the order is placed, the confirmation is rejected and a new preview is needed.

## Indexes

Primary keys and unique constraints already have indexes, which cover lookups by original ID. Five more are added:

| Index | Supports |
| --- | --- |
| `ix_cities_active_name` | Finding an active city by name |
| `ix_restaurants_active_city_open` | Open restaurants in a city |
| `ix_dishes_restaurant_price` | A restaurant's menu, optionally by price |
| `ix_dishes_orderable_diet_price` | Orderable dishes by diet and price |
| `ix_dish_allergens_allergen_id` | Dishes containing an allergen |

Every index makes writes slower and uses space, so there are none for spice level, rating or cuisine yet. The city and orderable-dish indexes include only active rows, which keeps them small, but queries must include the same conditions to use them.

With 3,000 generated dishes, PostgreSQL's query plans used both dish indexes. It read the 120-row restaurants table directly, which is normal at that size.

## Connections

| Setting | Default | Purpose |
| --- | --- | --- |
| `DATABASE_POOL_SIZE` | 5 | Connections kept open |
| `DATABASE_MAX_OVERFLOW` | 5 | Extra connections under load |
| `DATABASE_POOL_TIMEOUT_SECONDS` | 5 | Longest wait for a free connection |
| `DATABASE_POOL_RECYCLE_SECONDS` | 1800 | Replace connections older than this |
| `DATABASE_CONNECT_TIMEOUT_SECONDS` | 5 | Longest wait to connect |
| `DATABASE_STATEMENT_TIMEOUT_SECONDS` | 10 | Longest a single query may run |
| `DATABASE_READINESS_TIMEOUT_SECONDS` | 2 | Longest a health check may take |

Each application process can use up to pool size plus overflow, 10 by default. Ten processes could need 100 connections, which is PostgreSQL's own default limit, so plan these numbers together.

Connections are tested before use, so the application recovers after a database restart without being restarted itself.

`/health/ready` runs `SELECT 1`. This proves the database answers, **not** that migrations have been applied. If every connection is busy, readiness also fails.

## Migrations

Run these from `backend/`:

```powershell
uv run alembic current                 # Version of this database
uv run alembic history                 # All versions
uv run alembic check                   # Do the models match the database?
uv run alembic upgrade head --sql      # Show the SQL without running it
uv run alembic upgrade head            # Apply all migrations
uv run alembic revision --autogenerate --rev-id 0005 -m "describe the change"
```

Always read a generated migration before applying it.

`alembic downgrade base` deletes every table and its data. Use it only on a disposable database.

The application never migrates by itself. Several copies starting together could otherwise race, and a bad migration would take them all down. In deployment, run `alembic upgrade head` once, before starting the new version.

## DBeaver

Create a PostgreSQL connection with these values:

| Field | Value |
| --- | --- |
| Host | `127.0.0.1` |
| Port | `15432` |
| Database | `twiggy` |
| Username | `twiggy` |
| Password | `POSTGRES_PASSWORD` from `.env` |

SSL is not needed for the local container. The tables are under `twiggy` > Schemas > `public` > Tables.

## Backup and restore

From the project root. The backup is written inside the container and then copied, because PowerShell can damage binary data sent through `>`.

```powershell
# Back up
New-Item -ItemType Directory -Force backups | Out-Null
docker compose exec postgres pg_dump -U twiggy -Fc -f /tmp/twiggy.dump twiggy
docker compose cp postgres:/tmp/twiggy.dump backups/twiggy.dump

# Restore into a new database, leaving the current one untouched
docker compose cp backups/twiggy.dump postgres:/tmp/restore.dump
docker compose exec postgres createdb -U twiggy twiggy_restored
docker compose exec postgres pg_restore -U twiggy --exit-on-error -d twiggy_restored /tmp/restore.dump
```

Check the restored data before pointing `DATABASE_URL` at it. Git ignores `.dump` files.

## Production

- Use a managed PostgreSQL service on a private network. Do not expose it to the internet.
- TLS with certificate and hostname checks is required. The application refuses to start in production without it. If the provider has its own certificate authority, set `DATABASE_SSL_CA_FILE`.
- Use a separate database user for the application, without permission to change tables. Run migrations with a different user.
- Turn on the provider's automatic backups and practise a restore.
- A connection pooler in transaction mode, such as PgBouncer, may need changes to the asyncpg settings.
