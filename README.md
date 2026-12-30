# Aurelia Academy

A polished course-learning portal built with Python, OOP and Streamlit. Data is stored locally in JSON files; course materials and assignment uploads are saved locally under `uploads/`.

## Project concepts and dependencies

- Application logic uses Python functions, conditions, loops, lists, dictionaries, JSON files and OOP classes/inheritance.
- Streamlit is the only third-party package; it provides the interface, forms, uploads and built-in charts.
- No Plotly, Pandas, JavaScript framework, web API or database is required. Small embedded HTML/CSS blocks are only for the requested visual styling.

## Run locally

1. Create/activate a virtual environment.
2. Install dependencies with `pip install -r requirements.txt`.
3. Configure the admin invitation key in `.streamlit/secrets.toml`, then start the dashboard:

Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and replace the placeholder with a private admin invitation key before starting the app. Never commit `.streamlit/secrets.toml`. Alternatively, set the `AURELIA_ADMIN_KEY` environment variable, which takes precedence over Streamlit secrets.

Run the app with `streamlit run project.py`.

This app is intended for local demos and coursework; for real production use, replace JSON storage and SHA-256 password storage with a secured database and a stronger password-hashing system.

## Included features

- Separate administrator and student workspaces
- Course catalog create, edit and delete controls
- Enrollment requests, approval/decline and completion tracking
- Admin charts for enrollment stages and course activity
- Separate admin areas for course management, enrollments, materials, assignment reviews and student reviews
- Assignment review statuses with instructor feedback returned to students
- Automatic entry to the admin dashboard after successful administrator registration
- Course notes, reading material and assignment-brief uploads/downloads
- Student assignment submissions and admin downloads
- Course completion reviews, star ratings and public review cards
- JSON persistence, unique IDs and password hashing

## Administrator access

There is no hardcoded administrator login. Open **Create account**, choose **Administrator**, and enter the invitation key configured in `.streamlit/secrets.toml` (or in the `AURELIA_ADMIN_KEY` environment variable). The invitation key is used only to authorize administrator registration. After creating the account, the app signs the administrator in and opens the admin dashboard. On later visits, sign in with that administrator account's email and password.

Account records and course activity are kept in local JSON files under `data/`; passwords are stored as hashes, not readable passwords. Runtime JSON data and uploaded files are excluded from Git so private account details and learning materials are not published. The app creates its data files automatically when needed.
