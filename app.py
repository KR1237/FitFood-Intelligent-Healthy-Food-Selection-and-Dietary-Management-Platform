"""
FitFood — Personalized Fitness, Food & Exercise + Cloud Kitchen
=========================================================================

A complete, single-file Flask application for fitness users who want
personalized healthy food, exercise recommendations AND a cloud-kitchen
ordering module for diet meals.

FIX in this version:
  - After "Place Order", user is redirected to a friendly "Thank You" page
    (never a 500/505 error). The bill is still available from the Orders page.
  - Order INSERT is now backward-compatible: if the DB is missing the `tax`
    column, it falls back to a tax-less insert automatically.
  - Thank-you page has zero DB dependency — always renders successfully.

Full Feature List
-----------------
* Landing page, hero, features, about, chatbot info, contact & footer
* Scrollable Sign-Up with rich profile (fitness, food, exercise, injuries)
* Sign-In with hashed passwords + session
* Personalized Dashboard: nutrition, meals, workouts, history
* 🤖 Food Assistant chatbot  (context-aware, "Change Food")
* 💪 Exercise Assistant chatbot ("Change Exercise")
* 🍱 Cloud Kitchen — database-backed menu with administrator item and price management
* Separate user and administrator login
* Administrator dashboard showing user sessions and page activity
* 🧾 Order bills / tax invoices with GST 5%
* Full profile editing that feeds back into both recommendation engines
* Structured food (~40) + exercise (~40) + menu (~26) databases

Tech Stack
----------
* Backend  : Python Flask
* Database : SQLite
* Frontend : Vanilla HTML / CSS / JavaScript (Jinja2 templates)
* Food and fruit cards use real remote image URLs; internet is required to load photos

Run
---
    pip install -r requirements.txt
    python app.py
    open http://127.0.0.1:5000

Demo credentials (seeded automatically):
    Email: user@fitfood.com
    Password: User@123

Safety
------
Food, exercise and cloud-kitchen menu recommendations are for general
wellness purposes and are NOT a substitute for professional medical,
nutritional, or fitness advice.
"""

# ============================================================
# IMPORTS
# ============================================================
import os
import re
import json
import math
import sqlite3
import secrets
from datetime import datetime, timedelta
from functools import wraps

from flask import (
    Flask, request, redirect, url_for, session, jsonify,
    render_template_string, g
)
from jinja2 import DictLoader
from werkzeug.security import generate_password_hash, check_password_hash


# ============================================================
# CONFIG
# ============================================================
APP_DIR     = os.path.dirname(os.path.abspath(__file__))
def _choose_database_path():
    configured = os.environ.get("WK_DB")
    if configured:
        return os.path.abspath(configured)
    candidates = list(dict.fromkeys([
        os.path.join(APP_DIR, "fitfood.db"),
        os.path.abspath("fitfood.db"),
        os.path.join(os.path.dirname(APP_DIR), "fitfood.db"),
    ]))
    existing = [p for p in candidates if os.path.isfile(p)]
    if not existing:
        return candidates[0]
    def _db_score(path):
        try:
            con = sqlite3.connect(path)
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            orders = con.execute("SELECT COUNT(*) FROM orders").fetchone()[0] if "orders" in tables else 0
            users = con.execute("SELECT COUNT(*) FROM users").fetchone()[0] if "users" in tables else 0
            con.close()
            return (orders, users, os.path.getmtime(path))
        except Exception:
            return (0, 0, os.path.getmtime(path))
    return max(existing, key=_db_score)
# Select the existing database that contains the most saved orders/users.
# This is important on Windows when start.bat, VS Code, or a terminal launch
# the app with different working directories.
DB_PATH = _choose_database_path()
HOST        = os.environ.get("WK_HOST", "127.0.0.1")
PORT        = int(os.environ.get("WK_PORT", "5000"))
SECRET_KEY  = os.environ.get("WK_SECRET", secrets.token_hex(32))

FITNESS_GOALS = [
    "Weight Loss", "Weight Gain", "Muscle Building",
    "Maintain Weight", "General Fitness",
]
ACTIVITY_LEVELS = ["Sedentary", "Lightly Active", "Moderately Active", "Very Active"]
FOOD_PREFERENCES = ["Vegetarian", "Non-Vegetarian", "Vegan"]
GENDER_OPTIONS   = ["Male", "Female", "Other", "Prefer not to say"]
MEAL_TIMES       = ["morning", "afternoon", "evening", "night"]
MEAL_LABELS      = {
    "morning":   "🌅 Morning",
    "afternoon": "☀️ Afternoon",
    "evening":   "🌆 Evening",
    "night":     "🌙 Night",
}

FITNESS_LEVELS = ["Beginner", "Intermediate", "Advanced"]
EQUIPMENT_OPTIONS = ["None (bodyweight only)", "Basic home equipment", "Gym access"]
AVAILABLE_TIMES = [15, 20, 30, 45, 60]
EXERCISE_SESSIONS = ["morning", "afternoon", "evening", "night"]
EXERCISE_LABELS = {
    "morning":   "🌅 Morning Energizer",
    "afternoon": "☀️ Afternoon Workout",
    "evening":   "🌆 Evening Session",
    "night":     "🌙 Night Wind-down",
}

# Cloud kitchen constants
CK_CATEGORIES = ["All", "Breakfast", "Lunch", "Dinner", "Snacks", "Salads", "Beverages", "Fruits"]
CK_DELIVERY_SLOTS = ["10:00 – 12:00", "12:00 – 14:00", "14:00 – 16:00",
                     "16:00 – 18:00", "18:00 – 20:00", "20:00 – 22:00"]
CK_DELIVERY_FEE = 30
CK_FREE_DELIVERY_THRESHOLD = 500
CK_GST_RATE = 0.05     # 5% GST on food


# ============================================================
# 🌿 FOOD DATABASE
# ============================================================
FOOD_DATABASE = [
    {"id": 1, "name": "Masala Vegetable Oats", "meal": "morning", "category": "Porridge",
     "calories": 250, "protein": 10, "carbs": 40, "fat": 6,
     "ingredients": "Rolled oats, milk, carrot, peas, onion, turmeric, pepper",
     "veg": True, "vegan": False, "allergens": ["dairy"], "icon": "🥣",
     "goals": ["Weight Loss", "Maintain Weight", "General Fitness"]},
    {"id": 2, "name": "Vegetable Poha", "meal": "morning", "category": "Indian Breakfast",
     "calories": 220, "protein": 5, "carbs": 42, "fat": 4,
     "ingredients": "Flattened rice, peas, carrot, mustard seeds, curry leaves, lemon",
     "veg": True, "vegan": True, "allergens": [], "icon": "🍚",
     "goals": ["Weight Loss", "General Fitness", "Maintain Weight"]},
    {"id": 3, "name": "Idli with Sambar", "meal": "morning", "category": "South Indian",
     "calories": 200, "protein": 6, "carbs": 38, "fat": 2,
     "ingredients": "Rice, urad dal, sambar (toor dal, vegetables, tamarind)",
     "veg": True, "vegan": True, "allergens": [], "icon": "🥟",
     "goals": ["Weight Loss", "General Fitness"]},
    {"id": 4, "name": "Moong Dal Chilla", "meal": "morning", "category": "Protein Breakfast",
     "calories": 210, "protein": 12, "carbs": 25, "fat": 6,
     "ingredients": "Moong dal, onion, green chilli, coriander, ginger",
     "veg": True, "vegan": True, "allergens": [], "icon": "🥞",
     "goals": ["Muscle Building", "Weight Loss", "Maintain Weight", "General Fitness"]},
    {"id": 5, "name": "Paneer Paratha", "meal": "morning", "category": "Indian Breakfast",
     "calories": 340, "protein": 14, "carbs": 38, "fat": 14,
     "ingredients": "Whole wheat flour, paneer, spices, ghee",
     "veg": True, "vegan": False, "allergens": ["dairy", "gluten"], "icon": "🫓",
     "goals": ["Weight Gain", "Muscle Building", "Maintain Weight"]},
    {"id": 6, "name": "Boiled Eggs with Toast", "meal": "morning", "category": "High Protein",
     "calories": 230, "protein": 15, "carbs": 22, "fat": 10,
     "ingredients": "2 boiled eggs, whole wheat bread, black pepper",
     "veg": False, "vegan": False, "allergens": ["eggs", "gluten"], "icon": "🥚",
     "goals": ["Muscle Building", "Weight Loss", "Maintain Weight", "General Fitness"]},
    {"id": 7, "name": "Greek Yogurt with Berries", "meal": "morning", "category": "Protein Bowl",
     "calories": 180, "protein": 15, "carbs": 18, "fat": 4,
     "ingredients": "Greek yogurt, strawberries, blueberries, honey, chia seeds",
     "veg": True, "vegan": False, "allergens": ["dairy"], "icon": "🍓",
     "goals": ["Weight Loss", "Muscle Building", "General Fitness"]},
    {"id": 8, "name": "Besan Chilla", "meal": "morning", "category": "Protein Breakfast",
     "calories": 200, "protein": 10, "carbs": 22, "fat": 7,
     "ingredients": "Gram flour, tomato, onion, coriander, spices",
     "veg": True, "vegan": True, "allergens": [], "icon": "🥞",
     "goals": ["Weight Loss", "Maintain Weight", "General Fitness"]},
    {"id": 9, "name": "Vegetable Upma", "meal": "morning", "category": "South Indian",
     "calories": 230, "protein": 6, "carbs": 38, "fat": 7,
     "ingredients": "Semolina, carrot, peas, beans, mustard seeds, curry leaves",
     "veg": True, "vegan": True, "allergens": ["gluten"], "icon": "🍲",
     "goals": ["Weight Loss", "General Fitness", "Maintain Weight"]},
    {"id": 10, "name": "Overnight Oats with Nuts", "meal": "morning", "category": "Porridge",
     "calories": 320, "protein": 12, "carbs": 45, "fat": 10,
     "ingredients": "Oats, almond milk, almonds, walnuts, banana, chia seeds",
     "veg": True, "vegan": True, "allergens": ["nuts"], "icon": "🥣",
     "goals": ["Weight Gain", "Muscle Building", "General Fitness"]},
    {"id": 11, "name": "Paneer Vegetable Bowl", "meal": "afternoon", "category": "Protein Bowl",
     "calories": 380, "protein": 22, "carbs": 28, "fat": 18,
     "ingredients": "Paneer, broccoli, bell peppers, olive oil, spices, brown rice",
     "veg": True, "vegan": False, "allergens": ["dairy"], "icon": "🥗",
     "goals": ["Muscle Building", "Maintain Weight", "General Fitness"]},
    {"id": 12, "name": "Grilled Chicken with Quinoa", "meal": "afternoon", "category": "High Protein",
     "calories": 420, "protein": 35, "carbs": 35, "fat": 12,
     "ingredients": "Chicken breast, quinoa, spinach, olive oil, lemon, herbs",
     "veg": False, "vegan": False, "allergens": [], "icon": "🍗",
     "goals": ["Muscle Building", "Weight Loss", "Maintain Weight"]},
    {"id": 13, "name": "Brown Rice with Dal", "meal": "afternoon", "category": "Indian Thali",
     "calories": 380, "protein": 14, "carbs": 65, "fat": 6,
     "ingredients": "Brown rice, toor dal, tomato, cumin, turmeric, coriander",
     "veg": True, "vegan": True, "allergens": [], "icon": "🍛",
     "goals": ["Maintain Weight", "General Fitness", "Weight Loss"]},
    {"id": 14, "name": "Rajma Chawal", "meal": "afternoon", "category": "Indian Thali",
     "calories": 400, "protein": 15, "carbs": 70, "fat": 6,
     "ingredients": "Kidney beans, rice, tomato, onion, ginger, garam masala",
     "veg": True, "vegan": True, "allergens": [], "icon": "🍛",
     "goals": ["Maintain Weight", "General Fitness", "Weight Gain"]},
    {"id": 15, "name": "Chickpea Salad Bowl", "meal": "afternoon", "category": "Salad",
     "calories": 320, "protein": 15, "carbs": 45, "fat": 8,
     "ingredients": "Chickpeas, cucumber, tomato, olive oil, lemon, herbs",
     "veg": True, "vegan": True, "allergens": [], "icon": "🥗",
     "goals": ["Weight Loss", "Maintain Weight", "General Fitness"]},
    {"id": 16, "name": "Fish Curry with Rice", "meal": "afternoon", "category": "High Protein",
     "calories": 420, "protein": 30, "carbs": 55, "fat": 10,
     "ingredients": "Fish (salmon or tilapia), rice, coconut milk, tomato, spices",
     "veg": False, "vegan": False, "allergens": ["fish"], "icon": "🐟",
     "goals": ["Muscle Building", "Maintain Weight", "General Fitness"]},
    {"id": 17, "name": "Vegetable Khichdi", "meal": "afternoon", "category": "Comfort",
     "calories": 340, "protein": 12, "carbs": 55, "fat": 6,
     "ingredients": "Rice, moong dal, carrot, peas, cauliflower, turmeric, ghee",
     "veg": True, "vegan": False, "allergens": ["dairy"], "icon": "🍲",
     "goals": ["Weight Loss", "General Fitness", "Maintain Weight"]},
    {"id": 18, "name": "Palak Paneer with Roti", "meal": "afternoon", "category": "Indian Thali",
     "calories": 400, "protein": 18, "carbs": 40, "fat": 18,
     "ingredients": "Spinach, paneer, tomato, onion, cream, whole wheat roti",
     "veg": True, "vegan": False, "allergens": ["dairy", "gluten"], "icon": "🥬",
     "goals": ["Muscle Building", "Maintain Weight", "Weight Gain"]},
    {"id": 19, "name": "Sprouts Salad", "meal": "afternoon", "category": "Salad",
     "calories": 220, "protein": 14, "carbs": 30, "fat": 4,
     "ingredients": "Moong sprouts, onion, tomato, lemon, coriander, chaat masala",
     "veg": True, "vegan": True, "allergens": [], "icon": "🌱",
     "goals": ["Weight Loss", "Muscle Building", "General Fitness"]},
    {"id": 20, "name": "Tofu Stir Fry with Quinoa", "meal": "afternoon", "category": "Protein Bowl",
     "calories": 380, "protein": 22, "carbs": 40, "fat": 14,
     "ingredients": "Tofu, quinoa, bell peppers, broccoli, soy sauce, sesame oil",
     "veg": True, "vegan": True, "allergens": ["soy"], "icon": "🥘",
     "goals": ["Muscle Building", "Weight Loss", "Maintain Weight"]},
    {"id": 21, "name": "Roasted Chana", "meal": "evening", "category": "Snack",
     "calories": 180, "protein": 10, "carbs": 25, "fat": 4,
     "ingredients": "Roasted chickpeas, salt, chilli powder, lemon",
     "veg": True, "vegan": True, "allergens": [], "icon": "🥜",
     "goals": ["Weight Loss", "Maintain Weight", "General Fitness"]},
    {"id": 22, "name": "Mixed Nuts Bowl", "meal": "evening", "category": "Snack",
     "calories": 220, "protein": 6, "carbs": 8, "fat": 18,
     "ingredients": "Almonds, walnuts, cashews, pistachios, raisins",
     "veg": True, "vegan": True, "allergens": ["nuts"], "icon": "🥜",
     "goals": ["Weight Gain", "Muscle Building", "General Fitness"]},
    {"id": 23, "name": "Fruit Smoothie", "meal": "evening", "category": "Drink",
     "calories": 220, "protein": 8, "carbs": 40, "fat": 4,
     "ingredients": "Banana, mango, yogurt, honey, ice",
     "veg": True, "vegan": False, "allergens": ["dairy"], "icon": "🥤",
     "goals": ["Weight Gain", "General Fitness", "Maintain Weight"]},
    {"id": 24, "name": "Boiled Corn Chaat", "meal": "evening", "category": "Snack",
     "calories": 150, "protein": 5, "carbs": 30, "fat": 2,
     "ingredients": "Boiled sweet corn, onion, lemon, chaat masala, coriander",
     "veg": True, "vegan": True, "allergens": [], "icon": "🌽",
     "goals": ["Weight Loss", "General Fitness", "Maintain Weight"]},
    {"id": 25, "name": "Sprouts Chaat", "meal": "evening", "category": "Snack",
     "calories": 180, "protein": 12, "carbs": 25, "fat": 3,
     "ingredients": "Mixed sprouts, tomato, onion, lemon, chaat masala",
     "veg": True, "vegan": True, "allergens": [], "icon": "🌱",
     "goals": ["Weight Loss", "Muscle Building", "General Fitness"]},
    {"id": 26, "name": "Vegetable Sandwich", "meal": "evening", "category": "Snack",
     "calories": 240, "protein": 8, "carbs": 35, "fat": 8,
     "ingredients": "Whole wheat bread, cucumber, tomato, lettuce, hummus",
     "veg": True, "vegan": True, "allergens": ["gluten"], "icon": "🥪",
     "goals": ["Maintain Weight", "General Fitness", "Weight Loss"]},
    {"id": 27, "name": "Greek Yogurt Cup", "meal": "evening", "category": "Protein Snack",
     "calories": 120, "protein": 12, "carbs": 8, "fat": 4,
     "ingredients": "Greek yogurt, honey, chia seeds",
     "veg": True, "vegan": False, "allergens": ["dairy"], "icon": "🥛",
     "goals": ["Weight Loss", "Muscle Building", "General Fitness"]},
    {"id": 28, "name": "Boiled Egg Whites", "meal": "evening", "category": "High Protein",
     "calories": 70, "protein": 15, "carbs": 1, "fat": 0,
     "ingredients": "3 boiled egg whites, salt, black pepper",
     "veg": False, "vegan": False, "allergens": ["eggs"], "icon": "🥚",
     "goals": ["Muscle Building", "Weight Loss"]},
    {"id": 29, "name": "Protein Shake", "meal": "evening", "category": "Drink",
     "calories": 220, "protein": 25, "carbs": 18, "fat": 5,
     "ingredients": "Whey protein, banana, almond milk, peanut butter",
     "veg": True, "vegan": False, "allergens": ["dairy", "nuts"], "icon": "🥤",
     "goals": ["Muscle Building", "Weight Gain"]},
    {"id": 30, "name": "Masala Oats Cup", "meal": "evening", "category": "Snack",
     "calories": 200, "protein": 8, "carbs": 32, "fat": 5,
     "ingredients": "Oats, water, tomato, onion, spices",
     "veg": True, "vegan": True, "allergens": [], "icon": "🥣",
     "goals": ["Weight Loss", "General Fitness", "Maintain Weight"]},
    {"id": 31, "name": "Vegetable Soup with Roti", "meal": "night", "category": "Light Dinner",
     "calories": 280, "protein": 8, "carbs": 45, "fat": 6,
     "ingredients": "Mixed vegetables, tomato, herbs, whole wheat roti",
     "veg": True, "vegan": True, "allergens": ["gluten"], "icon": "🍲",
     "goals": ["Weight Loss", "General Fitness", "Maintain Weight"]},
    {"id": 32, "name": "Grilled Paneer with Salad", "meal": "night", "category": "Protein Bowl",
     "calories": 340, "protein": 22, "carbs": 20, "fat": 20,
     "ingredients": "Paneer, lettuce, cucumber, tomato, olive oil, herbs",
     "veg": True, "vegan": False, "allergens": ["dairy"], "icon": "🧀",
     "goals": ["Muscle Building", "Maintain Weight", "Weight Loss"]},
    {"id": 33, "name": "Chicken Soup with Vegetables", "meal": "night", "category": "Light Dinner",
     "calories": 280, "protein": 25, "carbs": 20, "fat": 10,
     "ingredients": "Chicken, carrot, celery, onion, herbs, broth",
     "veg": False, "vegan": False, "allergens": [], "icon": "🍲",
     "goals": ["Weight Loss", "Muscle Building", "Maintain Weight"]},
    {"id": 34, "name": "Dal Tadka with Roti", "meal": "night", "category": "Indian Thali",
     "calories": 320, "protein": 12, "carbs": 50, "fat": 8,
     "ingredients": "Yellow dal, ghee, cumin, garlic, whole wheat roti",
     "veg": True, "vegan": False, "allergens": ["dairy", "gluten"], "icon": "🍛",
     "goals": ["Maintain Weight", "General Fitness", "Weight Loss"]},
    {"id": 35, "name": "Vegetable Stir Fry", "meal": "night", "category": "Light Dinner",
     "calories": 240, "protein": 8, "carbs": 30, "fat": 10,
     "ingredients": "Broccoli, bell peppers, zucchini, soy sauce, sesame oil",
     "veg": True, "vegan": True, "allergens": ["soy"], "icon": "🥘",
     "goals": ["Weight Loss", "General Fitness", "Maintain Weight"]},
    {"id": 36, "name": "Grilled Fish with Vegetables", "meal": "night", "category": "High Protein",
     "calories": 350, "protein": 32, "carbs": 15, "fat": 18,
     "ingredients": "Grilled fish fillet, asparagus, cherry tomatoes, lemon, olive oil",
     "veg": False, "vegan": False, "allergens": ["fish"], "icon": "🐟",
     "goals": ["Muscle Building", "Weight Loss", "Maintain Weight"]},
    {"id": 37, "name": "Moong Dal Khichdi", "meal": "night", "category": "Comfort",
     "calories": 300, "protein": 12, "carbs": 50, "fat": 5,
     "ingredients": "Moong dal, rice, turmeric, ghee, cumin",
     "veg": True, "vegan": False, "allergens": ["dairy"], "icon": "🍲",
     "goals": ["Weight Loss", "General Fitness", "Maintain Weight"]},
    {"id": 38, "name": "Cottage Cheese Salad", "meal": "night", "category": "Salad",
     "calories": 260, "protein": 20, "carbs": 15, "fat": 14,
     "ingredients": "Cottage cheese, cucumber, tomato, olive oil, herbs",
     "veg": True, "vegan": False, "allergens": ["dairy"], "icon": "🥗",
     "goals": ["Muscle Building", "Weight Loss", "Maintain Weight"]},
    {"id": 39, "name": "Tofu Curry with Brown Rice", "meal": "night", "category": "Protein Bowl",
     "calories": 360, "protein": 20, "carbs": 45, "fat": 12,
     "ingredients": "Tofu, coconut milk, brown rice, spices, coriander",
     "veg": True, "vegan": True, "allergens": ["soy"], "icon": "🍛",
     "goals": ["Muscle Building", "Maintain Weight", "General Fitness"]},
    {"id": 40, "name": "Chicken Tikka with Salad", "meal": "night", "category": "High Protein",
     "calories": 320, "protein": 35, "carbs": 12, "fat": 14,
     "ingredients": "Chicken tikka, lettuce, onion, tomato, mint chutney",
     "veg": False, "vegan": False, "allergens": ["dairy"], "icon": "🍗",
     "goals": ["Muscle Building", "Weight Loss", "Maintain Weight"]},
]


# ============================================================
# 💪 EXERCISE DATABASE
# ============================================================
EXERCISE_DATABASE = [
    {"id": 1, "name": "Brisk Walking", "session": "morning", "category": "Cardio",
     "muscles": "Full body", "duration_min": 30, "intensity": "Low",
     "calories_per_min": 4.5, "difficulty": "Beginner",
     "equipment": "None (bodyweight only)", "icon": "🚶",
     "goals": ["Weight Loss", "Maintain Weight", "General Fitness"],
     "contraindications": [],
     "description": "A steady, brisk walk.",
     "how_to": "3-minute warm-up, 25 minutes brisk, 2-minute cool-down.",
     "cautions": "Wear comfortable shoes."},
    {"id": 2, "name": "Jumping Jacks", "session": "morning", "category": "Cardio",
     "muscles": "Full body", "duration_min": 10, "intensity": "Medium",
     "calories_per_min": 8, "difficulty": "Beginner",
     "equipment": "None (bodyweight only)", "icon": "🤸",
     "goals": ["Weight Loss", "General Fitness"],
     "contraindications": ["knee", "ankle", "wrist"],
     "description": "Full-body warm-up.",
     "how_to": "3 sets of 30 seconds.",
     "cautions": "Land softly."},
    {"id": 3, "name": "Sun Salutation", "session": "morning", "category": "Yoga / Flexibility",
     "muscles": "Full body", "duration_min": 15, "intensity": "Medium",
     "calories_per_min": 5, "difficulty": "Intermediate",
     "equipment": "None (bodyweight only)", "icon": "🧘",
     "goals": ["General Fitness", "Maintain Weight", "Weight Loss"],
     "contraindications": ["back", "wrist", "shoulder"],
     "description": "Flowing yoga sequence.",
     "how_to": "6–8 rounds.",
     "cautions": "Move slowly."},
    {"id": 4, "name": "Light Jogging", "session": "morning", "category": "Cardio",
     "muscles": "Legs, core", "duration_min": 25, "intensity": "Medium",
     "calories_per_min": 8, "difficulty": "Intermediate",
     "equipment": "None (bodyweight only)", "icon": "🏃",
     "goals": ["Weight Loss", "General Fitness"],
     "contraindications": ["knee", "ankle", "shin"],
     "description": "Moderate jog.",
     "how_to": "3 min warm-up, 20 min jog, 2 min cool-down.",
     "cautions": "Stop if sharp pain."},
    {"id": 5, "name": "Skipping Rope", "session": "morning", "category": "Cardio",
     "muscles": "Legs, shoulders, core", "duration_min": 12, "intensity": "High",
     "calories_per_min": 12, "difficulty": "Intermediate",
     "equipment": "Basic home equipment", "icon": "🪢",
     "goals": ["Weight Loss", "Muscle Building"],
     "contraindications": ["knee", "ankle"],
     "description": "Intense cardio.",
     "how_to": "6 rounds 60s + 60s rest.",
     "cautions": "Land on balls of feet."},
    {"id": 6, "name": "Dynamic Stretching Flow", "session": "morning", "category": "Mobility",
     "muscles": "Full body", "duration_min": 10, "intensity": "Low",
     "calories_per_min": 3, "difficulty": "Beginner",
     "equipment": "None (bodyweight only)", "icon": "🤸",
     "goals": ["General Fitness", "Maintain Weight"],
     "contraindications": [],
     "description": "Prepares joints.",
     "how_to": "Arm circles, leg swings, torso twists.",
     "cautions": "Never bounce."},
    {"id": 7, "name": "Bodyweight Squats", "session": "morning", "category": "Strength",
     "muscles": "Legs, glutes", "duration_min": 15, "intensity": "Medium",
     "calories_per_min": 7, "difficulty": "Beginner",
     "equipment": "None (bodyweight only)", "icon": "🦵",
     "goals": ["Muscle Building", "Weight Loss", "General Fitness"],
     "contraindications": ["knee"],
     "description": "Lower body move.",
     "how_to": "3 sets of 15 reps.",
     "cautions": "Keep heels flat."},
    {"id": 8, "name": "Classic Push-ups", "session": "morning", "category": "Strength",
     "muscles": "Chest, shoulders, triceps, core", "duration_min": 12, "intensity": "Medium",
     "calories_per_min": 6, "difficulty": "Intermediate",
     "equipment": "None (bodyweight only)", "icon": "💪",
     "goals": ["Muscle Building", "General Fitness"],
     "contraindications": ["shoulder", "wrist"],
     "description": "Upper-body push.",
     "how_to": "3 sets of 8–12 reps.",
     "cautions": "Knees-down ok."},
    {"id": 9, "name": "Mountain Climbers", "session": "morning", "category": "Cardio / Core",
     "muscles": "Core, shoulders, legs", "duration_min": 10, "intensity": "High",
     "calories_per_min": 10, "difficulty": "Intermediate",
     "equipment": "None (bodyweight only)", "icon": "⛰️",
     "goals": ["Weight Loss", "Muscle Building", "General Fitness"],
     "contraindications": ["wrist", "shoulder"],
     "description": "Plank cardio.",
     "how_to": "4 rounds 30s + 30s rest.",
     "cautions": "Keep wrists straight."},
    {"id": 10, "name": "High Knees", "session": "morning", "category": "Cardio",
     "muscles": "Legs, core", "duration_min": 8, "intensity": "Medium",
     "calories_per_min": 8, "difficulty": "Beginner",
     "equipment": "None (bodyweight only)", "icon": "🏃‍♀️",
     "goals": ["Weight Loss", "General Fitness"],
     "contraindications": ["knee", "ankle"],
     "description": "Quick cardio.",
     "how_to": "4 rounds of 40s.",
     "cautions": "Land softly."},
    {"id": 11, "name": "Dumbbell Shoulder Press", "session": "afternoon", "category": "Strength",
     "muscles": "Shoulders, triceps", "duration_min": 20, "intensity": "Medium",
     "calories_per_min": 6, "difficulty": "Intermediate",
     "equipment": "Basic home equipment", "icon": "🏋️",
     "goals": ["Muscle Building", "Maintain Weight", "Weight Gain"],
     "contraindications": ["shoulder"],
     "description": "Strong shoulders.",
     "how_to": "4 sets of 8–10 reps.",
     "cautions": "Keep core braced."},
    {"id": 12, "name": "Barbell Back Squats", "session": "afternoon", "category": "Strength",
     "muscles": "Legs, glutes, core", "duration_min": 25, "intensity": "High",
     "calories_per_min": 7, "difficulty": "Advanced",
     "equipment": "Gym access", "icon": "🏋️‍♂️",
     "goals": ["Muscle Building", "Weight Gain"],
     "contraindications": ["knee", "back", "hip"],
     "description": "King of strength.",
     "how_to": "4 sets of 6–8 reps.",
     "cautions": "Use safety bars."},
    {"id": 13, "name": "Conventional Deadlift", "session": "afternoon", "category": "Strength",
     "muscles": "Back, glutes, hamstrings", "duration_min": 25, "intensity": "High",
     "calories_per_min": 7, "difficulty": "Advanced",
     "equipment": "Gym access", "icon": "🏋️",
     "goals": ["Muscle Building", "Weight Gain"],
     "contraindications": ["back", "hip"],
     "description": "Full-body strength.",
     "how_to": "4 sets of 5 reps.",
     "cautions": "Never round your back."},
    {"id": 14, "name": "Lat Pulldown", "session": "afternoon", "category": "Strength",
     "muscles": "Back, biceps", "duration_min": 20, "intensity": "Medium",
     "calories_per_min": 5, "difficulty": "Beginner",
     "equipment": "Gym access", "icon": "🎯",
     "goals": ["Muscle Building", "Maintain Weight"],
     "contraindications": ["shoulder"],
     "description": "Back exercise.",
     "how_to": "4 sets of 10–12 reps.",
     "cautions": "Do not swing."},
    {"id": 15, "name": "Bench Press", "session": "afternoon", "category": "Strength",
     "muscles": "Chest, shoulders, triceps", "duration_min": 20, "intensity": "High",
     "calories_per_min": 6, "difficulty": "Intermediate",
     "equipment": "Gym access", "icon": "🏋️",
     "goals": ["Muscle Building", "Weight Gain"],
     "contraindications": ["shoulder", "wrist"],
     "description": "Upper-body strength.",
     "how_to": "4 sets of 8 reps.",
     "cautions": "Always use a spotter."},
    {"id": 16, "name": "Walking Lunges", "session": "afternoon", "category": "Strength",
     "muscles": "Legs, glutes", "duration_min": 18, "intensity": "Medium",
     "calories_per_min": 6, "difficulty": "Beginner",
     "equipment": "None (bodyweight only)", "icon": "🚶‍♂️",
     "goals": ["Muscle Building", "Weight Loss", "General Fitness"],
     "contraindications": ["knee"],
     "description": "Single-leg strength.",
     "how_to": "3 sets of 12 steps each leg.",
     "cautions": "Keep torso upright."},
    {"id": 17, "name": "Forearm Plank", "session": "afternoon", "category": "Core",
     "muscles": "Core, shoulders", "duration_min": 8, "intensity": "Medium",
     "calories_per_min": 4, "difficulty": "Beginner",
     "equipment": "None (bodyweight only)", "icon": "🧱",
     "goals": ["Muscle Building", "Weight Loss", "General Fitness"],
     "contraindications": ["shoulder", "wrist"],
     "description": "Core isometric.",
     "how_to": "3 sets of 30–60s.",
     "cautions": "Do not let hips sag."},
    {"id": 18, "name": "Russian Twists", "session": "afternoon", "category": "Core",
     "muscles": "Obliques, core", "duration_min": 12, "intensity": "Medium",
     "calories_per_min": 5, "difficulty": "Beginner",
     "equipment": "None (bodyweight only)", "icon": "🌀",
     "goals": ["Weight Loss", "Muscle Building", "General Fitness"],
     "contraindications": ["back"],
     "description": "Rotational core.",
     "how_to": "3 sets of 20 twists.",
     "cautions": "Controlled movement."},
    {"id": 19, "name": "Bicycle Crunches", "session": "afternoon", "category": "Core",
     "muscles": "Abs, obliques", "duration_min": 10, "intensity": "Medium",
     "calories_per_min": 5, "difficulty": "Beginner",
     "equipment": "None (bodyweight only)", "icon": "🚴",
     "goals": ["Weight Loss", "Muscle Building", "General Fitness"],
     "contraindications": ["back", "neck"],
     "description": "Dynamic crunch.",
     "how_to": "3 sets of 20 total reps.",
     "cautions": "Support your neck."},
    {"id": 20, "name": "Kettlebell Swings", "session": "afternoon", "category": "Strength / Cardio",
     "muscles": "Glutes, hamstrings, core", "duration_min": 15, "intensity": "High",
     "calories_per_min": 10, "difficulty": "Advanced",
     "equipment": "Basic home equipment", "icon": "🔔",
     "goals": ["Weight Loss", "Muscle Building", "Weight Gain"],
     "contraindications": ["back", "shoulder"],
     "description": "Explosive hip hinge.",
     "how_to": "4 sets of 15 swings.",
     "cautions": "Master hip hinge first."},
    {"id": 21, "name": "Cycling", "session": "evening", "category": "Cardio",
     "muscles": "Legs, core", "duration_min": 30, "intensity": "Medium",
     "calories_per_min": 8, "difficulty": "Beginner",
     "equipment": "Basic home equipment", "icon": "🚴",
     "goals": ["Weight Loss", "General Fitness", "Maintain Weight"],
     "contraindications": ["knee"],
     "description": "Low-impact cardio.",
     "how_to": "30 minutes steady.",
     "cautions": "Adjust seat height."},
    {"id": 22, "name": "Swimming", "session": "evening", "category": "Cardio",
     "muscles": "Full body", "duration_min": 30, "intensity": "Medium",
     "calories_per_min": 9, "difficulty": "Intermediate",
     "equipment": "Gym access", "icon": "🏊",
     "goals": ["Weight Loss", "Muscle Building", "General Fitness"],
     "contraindications": [],
     "description": "Low-impact full body.",
     "how_to": "Swim 20–30 min.",
     "cautions": "Warm up first."},
    {"id": 23, "name": "Badminton", "session": "evening", "category": "Cardio",
     "muscles": "Full body", "duration_min": 30, "intensity": "Medium",
     "calories_per_min": 7, "difficulty": "Beginner",
     "equipment": "Gym access", "icon": "🏸",
     "goals": ["Weight Loss", "General Fitness", "Maintain Weight"],
     "contraindications": ["knee", "ankle"],
     "description": "Fun cardio sport.",
     "how_to": "2–3 games of 15 points.",
     "cautions": "Warm up ankles."},
    {"id": 24, "name": "Zumba / Dance Cardio", "session": "evening", "category": "Cardio",
     "muscles": "Full body", "duration_min": 25, "intensity": "Medium",
     "calories_per_min": 8, "difficulty": "Beginner",
     "equipment": "None (bodyweight only)", "icon": "💃",
     "goals": ["Weight Loss", "General Fitness"],
     "contraindications": ["knee"],
     "description": "Dance cardio.",
     "how_to": "25-minute routine.",
     "cautions": "Land softly."},
    {"id": 25, "name": "Yoga Flow", "session": "evening", "category": "Yoga / Flexibility",
     "muscles": "Full body", "duration_min": 30, "intensity": "Low",
     "calories_per_min": 3, "difficulty": "Beginner",
     "equipment": "None (bodyweight only)", "icon": "🧘‍♀️",
     "goals": ["General Fitness", "Maintain Weight", "Weight Loss"],
     "contraindications": [],
     "description": "Gentle yoga flow.",
     "how_to": "30-minute vinyasa.",
     "cautions": "Comfortable range."},
    {"id": 26, "name": "Bodyweight Circuit", "session": "evening", "category": "Strength",
     "muscles": "Full body", "duration_min": 20, "intensity": "Medium",
     "calories_per_min": 8, "difficulty": "Intermediate",
     "equipment": "None (bodyweight only)", "icon": "⚡",
     "goals": ["Weight Loss", "Muscle Building", "General Fitness"],
     "contraindications": ["knee", "wrist"],
     "description": "No-equipment circuit.",
     "how_to": "3 rounds: squats, push-ups, jacks, plank.",
     "cautions": "Modify any move."},
    {"id": 27, "name": "Wall Pilates", "session": "evening", "category": "Core",
     "muscles": "Core, glutes", "duration_min": 20, "intensity": "Low",
     "calories_per_min": 4, "difficulty": "Beginner",
     "equipment": "None (bodyweight only)", "icon": "🧘",
     "goals": ["Weight Loss", "General Fitness", "Maintain Weight"],
     "contraindications": [],
     "description": "Low-impact core.",
     "how_to": "20-minute routine.",
     "cautions": "Keep lower back pressed."},
    {"id": 28, "name": "Resistance Band Workout", "session": "evening", "category": "Strength",
     "muscles": "Full body", "duration_min": 20, "intensity": "Medium",
     "calories_per_min": 6, "difficulty": "Beginner",
     "equipment": "Basic home equipment", "icon": "🎗️",
     "goals": ["Muscle Building", "Maintain Weight", "Weight Loss"],
     "contraindications": ["shoulder"],
     "description": "Joint-friendly resistance.",
     "how_to": "3 sets each of band rows, squats, chest press, curls.",
     "cautions": "Inspect bands for wear."},
    {"id": 29, "name": "Tricep Dips", "session": "evening", "category": "Strength",
     "muscles": "Triceps, chest", "duration_min": 12, "intensity": "Medium",
     "calories_per_min": 6, "difficulty": "Intermediate",
     "equipment": "None (bodyweight only)", "icon": "💺",
     "goals": ["Muscle Building", "General Fitness"],
     "contraindications": ["shoulder", "wrist"],
     "description": "Chair-based arm move.",
     "how_to": "3 sets of 10 reps.",
     "cautions": "Elbows point back."},
    {"id": 30, "name": "Wall Sit", "session": "evening", "category": "Strength",
     "muscles": "Legs, glutes", "duration_min": 10, "intensity": "Medium",
     "calories_per_min": 5, "difficulty": "Beginner",
     "equipment": "None (bodyweight only)", "icon": "🧱",
     "goals": ["Muscle Building", "Weight Loss", "General Fitness"],
     "contraindications": ["knee"],
     "description": "Leg endurance.",
     "how_to": "3 sets of 30–60s.",
     "cautions": "Stop if knees ache."},
    {"id": 31, "name": "Gentle Evening Yoga", "session": "night", "category": "Yoga / Flexibility",
     "muscles": "Full body", "duration_min": 15, "intensity": "Low",
     "calories_per_min": 3, "difficulty": "Beginner",
     "equipment": "None (bodyweight only)", "icon": "🌙",
     "goals": ["General Fitness", "Maintain Weight"],
     "contraindications": [],
     "description": "Calming yoga.",
     "how_to": "Forward fold, cat-cow, child's pose.",
     "cautions": "Breathe slowly."},
    {"id": 32, "name": "Pranayama", "session": "night", "category": "Relaxation",
     "muscles": "Diaphragm", "duration_min": 10, "intensity": "Low",
     "calories_per_min": 2, "difficulty": "Beginner",
     "equipment": "None (bodyweight only)", "icon": "🌬️",
     "goals": ["General Fitness", "Maintain Weight"],
     "contraindications": [],
     "description": "Calming breathwork.",
     "how_to": "Inhale 4, hold 4, exhale 6.",
     "cautions": "Never force breath."},
    {"id": 33, "name": "Progressive Muscle Relaxation", "session": "night", "category": "Relaxation",
     "muscles": "Full body", "duration_min": 12, "intensity": "Low",
     "calories_per_min": 2, "difficulty": "Beginner",
     "equipment": "None (bodyweight only)", "icon": "😌",
     "goals": ["General Fitness", "Maintain Weight"],
     "contraindications": [],
     "description": "Tense-release.",
     "how_to": "Tense 5s, relax 10s.",
     "cautions": "Skip injured areas."},
    {"id": 34, "name": "Static Stretching", "session": "night", "category": "Mobility",
     "muscles": "Full body", "duration_min": 12, "intensity": "Low",
     "calories_per_min": 3, "difficulty": "Beginner",
     "equipment": "None (bodyweight only)", "icon": "🤸",
     "goals": ["General Fitness", "Maintain Weight", "Muscle Building"],
     "contraindications": [],
     "description": "Held stretches.",
     "how_to": "Hold each 30 seconds.",
     "cautions": "Never bounce."},
    {"id": 35, "name": "Child's Pose Flow", "session": "night", "category": "Yoga / Flexibility",
     "muscles": "Back, hips", "duration_min": 10, "intensity": "Low",
     "calories_per_min": 2, "difficulty": "Beginner",
     "equipment": "None (bodyweight only)", "icon": "🧎",
     "goals": ["General Fitness", "Maintain Weight"],
     "contraindications": ["knee"],
     "description": "Restorative.",
     "how_to": "Hold 3–5 min.",
     "cautions": "Pillow under knees if needed."},
    {"id": 36, "name": "Foam Rolling", "session": "night", "category": "Recovery",
     "muscles": "Full body", "duration_min": 15, "intensity": "Low",
     "calories_per_min": 3, "difficulty": "Beginner",
     "equipment": "Basic home equipment", "icon": "🛞",
     "goals": ["Muscle Building", "General Fitness", "Maintain Weight"],
     "contraindications": [],
     "description": "Self-massage.",
     "how_to": "Roll each muscle 60–90s.",
     "cautions": "Avoid joints."},
    {"id": 37, "name": "Cat-Cow Stretch", "session": "night", "category": "Mobility",
     "muscles": "Spine, core", "duration_min": 8, "intensity": "Low",
     "calories_per_min": 2, "difficulty": "Beginner",
     "equipment": "None (bodyweight only)", "icon": "🐈",
     "goals": ["General Fitness", "Maintain Weight"],
     "contraindications": [],
     "description": "Spinal mobility.",
     "how_to": "10–15 slow reps.",
     "cautions": "Sync with breath."},
    {"id": 38, "name": "Legs-Up-The-Wall Pose", "session": "night", "category": "Recovery",
     "muscles": "Legs, circulation", "duration_min": 10, "intensity": "Low",
     "calories_per_min": 2, "difficulty": "Beginner",
     "equipment": "None (bodyweight only)", "icon": "🦵",
     "goals": ["General Fitness", "Maintain Weight"],
     "contraindications": [],
     "description": "Restorative.",
     "how_to": "Hold 5–10 min.",
     "cautions": "Come out slowly."},
    {"id": 39, "name": "Neck & Shoulder Stretch", "session": "night", "category": "Mobility",
     "muscles": "Neck, shoulders", "duration_min": 10, "intensity": "Low",
     "calories_per_min": 2, "difficulty": "Beginner",
     "equipment": "None (bodyweight only)", "icon": "🙆",
     "goals": ["General Fitness", "Maintain Weight"],
     "contraindications": [],
     "description": "Release tension.",
     "how_to": "Head tilts, shoulder rolls.",
     "cautions": "Never roll head fully."},
    {"id": 40, "name": "Mindful Walking", "session": "night", "category": "Relaxation",
     "muscles": "Full body (light)", "duration_min": 15, "intensity": "Low",
     "calories_per_min": 3, "difficulty": "Beginner",
     "equipment": "None (bodyweight only)", "icon": "🌜",
     "goals": ["Weight Loss", "Maintain Weight", "General Fitness"],
     "contraindications": [],
     "description": "Slow walk.",
     "how_to": "Walk slowly.",
     "cautions": "Keep pace easy."},
]


# ============================================================
# 🍱 CLOUD KITCHEN MENU
# ============================================================
# Dish-specific static food photographs. Each built-in dish gets its own URL so
# unrelated cards do not all reuse one category placeholder.
FOOD_PHOTO_URLS = {
    "masala oats": "https://images.unsplash.com/photo-1517673132405-a56a62b18caf?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "masala vegetable oats": "https://images.unsplash.com/photo-1517673132405-a56a62b18caf?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "moong dal chilla": "https://images.unsplash.com/photo-1601050690597-df0568f70950?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "paneer paratha": "https://images.unsplash.com/photo-1626132647523-66f5bf380027?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "vegetable poha": "https://images.unsplash.com/photo-1606491956689-2ea866880c84?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "idli": "https://images.unsplash.com/photo-1589301760014-d929f3979adb?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "besan chilla": "https://images.unsplash.com/photo-1559847844-5315695dadae?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "vegetable upma": "https://images.unsplash.com/photo-1555939594-58d7cb561ad1?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "overnight oats": "https://images.unsplash.com/photo-1498837167922-ddd27525d352?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "chicken quinoa": "https://images.unsplash.com/photo-1532550907401-a500c9a57435?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "grilled chicken with quinoa": "https://images.unsplash.com/photo-1532550907401-a500c9a57435?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "paneer vegetable": "https://images.unsplash.com/photo-1631452180519-c014fe946bc7?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "brown rice": "https://images.unsplash.com/photo-1516684732162-798a0062be99?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "rajma": "https://images.unsplash.com/photo-1547592180-85f173990554?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "palak paneer": "https://images.unsplash.com/photo-1603894584373-5ac82b2ae398?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "grilled fish": "https://images.unsplash.com/photo-1519708227418-c8fd9a32b7a2?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "chicken tikka": "https://images.unsplash.com/photo-1599487488170-d11ec9c172f0?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "khichdi": "https://images.unsplash.com/photo-1569718212165-3a8278d5f624?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "tofu curry": "https://images.unsplash.com/photo-1512058564366-18510be2db19?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "dal tadka": "https://storage.googleapis.com/shy-pub/474920/e6bb1898-bde1-4f02-ba33-039b26a4577d-1780907530159.png",
    "roasted chana": "https://images.unsplash.com/photo-1599599810694-b5b37304c041?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "greek yogurt": "https://images.unsplash.com/photo-1488477181946-6428a0291777?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "sprouts chaat": "https://images.unsplash.com/photo-1512621776951-a57141f2eefd?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "egg whites": "https://images.unsplash.com/photo-1525351484163-7529414344d8?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "boiled eggs with toast": "https://images.unsplash.com/photo-1473093295043-cdd812d0e601?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "protein shake": "https://images.unsplash.com/photo-1553530666-ba11a7da3888?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "chickpea salad": "https://images.unsplash.com/photo-1540420773420-3366772f4999?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "sprouts salad": "https://images.unsplash.com/photo-1505576399274-565b52d4ac71?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "cottage cheese salad": "https://protibowls.com/wp-content/uploads/2025/01/no-background-top-view-soft-creamy-paneer-sala__1_-removebg-preview.png",
    "fruit smoothie": "https://images.unsplash.com/photo-1505252585461-04db1eb84625?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "buttermilk": "https://img.agenticbase.app/airecipeideas/posts/2026/march/31/indian-masala-chaas-spiced-buttermilk-cumin-curry-leaves-green-chili-fresh-ginger/hero-v1.webp",
    "green tea": "https://images.unsplash.com/photo-1556679343-c7306c1976bc?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "fish curry": "https://images.unsplash.com/photo-1504674900247-0877df9cc836?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "tofu stir fry": "https://images.unsplash.com/photo-1565299507177-b0ac66763828?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "mixed nuts": "https://images.unsplash.com/photo-1490474418585-ba9bad8fd0ea?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "boiled corn": "https://images.unsplash.com/photo-1551754655-cd27e38d2076?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "vegetable sandwich": "https://images.unsplash.com/photo-1528735602780-2552fd46c7af?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "vegetable soup": "https://images.unsplash.com/photo-1476224203421-9ac39bcb3327?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "grilled paneer": "https://images.unsplash.com/photo-1596797038530-2c107229654b?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "chicken soup": "https://images.unsplash.com/photo-1547592166-23ac45744acd?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "vegetable stir fry": "https://images.unsplash.com/photo-1540189549336-e6e99c3679fe?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "moong dal khichdi": "https://images.unsplash.com/photo-1490645935967-10de6ba17061?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "chicken tikka with salad": "https://images.unsplash.com/photo-1565299624946-b28f40a0ae38?auto=format&fit=crop&fm=jpg&q=85&w=1200",
    "paneer tikka": "https://catalogue.bikanervala.com/cdn/shop/files/Veg.PaneerTikkaPlater.jpg?v=1776256000&width=880",
}

# Locally bundled dish photographs: no third-party random image endpoint and no repeated generic fallback.
FOOD_LOCAL_IMAGE_MAP = {
    "masala oats": "masala_oats.jpg", "vegetable oats": "masala_oats.jpg", "oats bowl": "masala_oats.jpg",
    "vegetable poha": "vegetable_poha.jpg", "poha": "vegetable_poha.jpg",
    "idli": "idli_sambar.jpg", "sambar": "idli_sambar.jpg",
    "moong dal chilla": "moong_dal_chilla.jpg", "besan chilla": "besan_chilla.jpg", "chilla": "moong_dal_chilla.jpg",
    "paneer paratha": "paneer_paratha.jpg", "paratha": "paneer_paratha.jpg",
    "boiled eggs": "boiled_eggs.jpg", "egg whites": "boiled_eggs.jpg", "boiled egg": "boiled_eggs.jpg",
    "greek yogurt": "greek_yogurt.jpg", "yogurt parfait": "greek_yogurt.jpg",
    "vegetable upma": "vegetable_upma.jpg", "upma": "vegetable_upma.jpg",
    "overnight oats": "overnight_oats.jpg",
    "paneer vegetable": "paneer_bowl.jpg", "paneer bowl": "paneer_bowl.jpg",
    "grilled chicken": "grilled_chicken_quinoa.jpg", "chicken tikka": "grilled_chicken_quinoa.jpg",
    "brown rice": "brown_rice_dal.jpg", "toor dal": "brown_rice_dal.jpg",
    "rajma": "rajma_chawal.jpg", "kidney beans": "rajma_chawal.jpg",
    "chickpea salad": "chickpea_salad.jpg", "chopped chickpea": "chickpea_salad.jpg",
    "grilled fish": "grilled_fish.jpg", "fish with vegetables": "grilled_fish.jpg",
    "vegetable khichdi": "vegetable_khichdi.jpg", "moong dal khichdi": "vegetable_khichdi.jpg", "khichdi": "vegetable_khichdi.jpg",
    "palak paneer": "palak_paneer_roti.jpg",
    "sprouts salad": "sprouts_salad.jpg", "sprouts chaat": "sprouts_salad.jpg",
    "tofu stir fry": "tofu_stir_fry.jpg", "tofu curry": "tofu_stir_fry.jpg",
    "roasted chana": "roasted_chana.jpg", "chana cup": "roasted_chana.jpg",
    "mixed nuts": "mixed_nuts.jpg", "nuts bowl": "mixed_nuts.jpg",
    "fruit smoothie": "fruit_smoothie.jpg", "fresh fruit": "fruit_smoothie.jpg",
    "boiled corn": "corn_chaat.jpg", "corn chaat": "corn_chaat.jpg",
    "vegetable sandwich": "vegetable_sandwich.jpg",
    "paneer salad": "chickpea_salad.jpg",
    "green tea": "green_tea.jpg",
    "protein shake": "protein_shake.jpg",
    "chicken soup": "grilled_chicken_quinoa.jpg", "fish curry": "grilled_fish.jpg",
    "vegetable soup": "vegetable_khichdi.jpg", "vegetable stir fry": "tofu_stir_fry.jpg",
    "dal": "brown_rice_dal.jpg",
}

def _cloud_kitchen_image(name):
    n = (name or "").lower().replace("(", " ").replace(")", " ")
    # Exact dishes must never fall through to a visually similar but incorrect card.
    if "masala buttermilk" in n or "buttermilk" in n or "chaas" in n:
        return FOOD_PHOTO_URLS["buttermilk"]
    if "dal tadka" in n:
        return FOOD_PHOTO_URLS["dal tadka"]
    if "paneer tikka" in n:
        return FOOD_PHOTO_URLS["paneer tikka"]
    if "cottage cheese salad" in n or "paneer salad" in n:
        return FOOD_PHOTO_URLS["cottage cheese salad"]
    if "paneer vegetable bowl" in n:
        return "/static/food/paneer_bowl.jpg"
    if "brown rice" in n and "dal" in n:
        return "/static/food/brown_rice_dal.jpg"
    if "tofu curry" in n:
        return FOOD_PHOTO_URLS["tofu curry"]
    if "green tea" in n: return FOOD_PHOTO_URLS["green tea"]
    if "protein shake" in n: return FOOD_PHOTO_URLS["protein shake"]
    for phrase in sorted(FOOD_LOCAL_IMAGE_MAP, key=len, reverse=True):
        if phrase in n:
            return "/static/food/" + FOOD_LOCAL_IMAGE_MAP[phrase]
    return "/static/food/healthy_meal.jpg"

# The bundled Cloud Kitchen seed data was missing from the previous ZIP.
# Build the menu from the existing 40-item food catalogue so the database can
# initialize without relying on an undefined variable. Keep stable IDs 101-127.
CLOUD_KITCHEN_MENU = []
_CK_PRICES = [120, 90, 110, 100, 140, 130, 150, 95, 100, 160,
              180, 190, 170, 160, 150, 210, 140, 180, 130, 190,
              120, 100, 110, 150, 160, 175]
for _index, _food in enumerate(FOOD_DATABASE[:26]):
    CLOUD_KITCHEN_MENU.append({
        "id": 101 + _index,
        "name": _food["name"],
        "category": _food.get("category", "Healthy Meals"),
        "description": _food.get("ingredients", "Freshly prepared healthy meal"),
        "price": _CK_PRICES[_index],
        "image_url": _cloud_kitchen_image(_food["name"]),
        "calories": _food.get("calories", 0),
        "protein": _food.get("protein", 0),
        "carbs": _food.get("carbs", 0),
        "fat": _food.get("fat", 0),
        "veg": _food.get("veg", True),
        "vegan": _food.get("vegan", False),
        "icon": _food.get("icon", "🍽️"),
        "tags": _food.get("goals", []),
        "prep_time_min": 15,
        "ingredients": _food.get("ingredients", ""),
    })
CLOUD_KITCHEN_MENU.append({
    "id": 127, "name": "Paneer Tikka (6 pcs)", "category": "Snacks",
    "description": "Grilled paneer cubes marinated with Indian spices",
    "price": 180, "image_url": FOOD_PHOTO_URLS["paneer tikka"],
    "calories": 280, "protein": 18, "carbs": 12, "fat": 16,
    "veg": True, "vegan": False, "icon": "🧀",
    "tags": ["Muscle Building", "General Fitness"],
    "prep_time_min": 15, "ingredients": "Paneer, yoghurt, spices, capsicum"
})

# ============================================================
# 🗄️ DATABASE HELPERS
# ============================================================
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    os.makedirs(os.path.dirname(DB_PATH) or APP_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name        TEXT    NOT NULL,
            email            TEXT    UNIQUE NOT NULL,
            password_hash    TEXT    NOT NULL,
            age              INTEGER,
            gender           TEXT,
            height_cm        REAL,
            weight_kg        REAL,
            fitness_goal     TEXT,
            activity_level   TEXT,
            food_preference  TEXT,
            allergies        TEXT,
            disliked_foods   TEXT,
            fitness_level    TEXT,
            available_time_min INTEGER,
            equipment        TEXT,
            injuries         TEXT,
            created_at       TEXT    DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS meal_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            food_id INTEGER NOT NULL,
            meal_type TEXT NOT NULL,
            recommended_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS exercise_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            exercise_id INTEGER NOT NULL,
            session_type TEXT NOT NULL,
            recommended_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            order_number TEXT NOT NULL,
            items_json TEXT NOT NULL,
            subtotal REAL NOT NULL,
            tax REAL DEFAULT 0,
            delivery_fee REAL NOT NULL,
            total REAL NOT NULL,
            address TEXT NOT NULL,
            phone TEXT NOT NULL,
            delivery_slot TEXT NOT NULL,
            notes TEXT,
            status TEXT DEFAULT 'Confirmed',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS order_status_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            status TEXT NOT NULL,
            changed_at TEXT DEFAULT CURRENT_TIMESTAMP,
            changed_by TEXT DEFAULT 'system'
        );
        CREATE TABLE IF NOT EXISTS admins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS password_reset_codes (
            id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT NOT NULL,
            account_id INTEGER NOT NULL, code_hash TEXT NOT NULL,
            expires_at TEXT NOT NULL, used INTEGER NOT NULL DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS menu_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, category TEXT NOT NULL,
            description TEXT DEFAULT '', price REAL NOT NULL DEFAULT 0, image_url TEXT DEFAULT '',
            calories INTEGER DEFAULT 0, protein INTEGER DEFAULT 0, carbs INTEGER DEFAULT 0,
            fat INTEGER DEFAULT 0, veg INTEGER DEFAULT 1, vegan INTEGER DEFAULT 0,
            icon TEXT DEFAULT '🍽️', tags_json TEXT DEFAULT '[]', prep_time_min INTEGER DEFAULT 10,
            ingredients TEXT DEFAULT '', active INTEGER DEFAULT 1,
            deleted INTEGER NOT NULL DEFAULT 0, stock_qty INTEGER NOT NULL DEFAULT 50,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS user_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, session_token TEXT UNIQUE NOT NULL,
            user_id INTEGER NOT NULL, login_at TEXT DEFAULT CURRENT_TIMESTAMP,
            last_seen TEXT DEFAULT CURRENT_TIMESTAMP, logout_at TEXT,
            ip_address TEXT DEFAULT '', user_agent TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS user_activity (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            session_token TEXT NOT NULL, activity TEXT NOT NULL, endpoint TEXT DEFAULT '',
            method TEXT DEFAULT 'GET', status_code INTEGER DEFAULT 200,
            occurred_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS exercise_completions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            exercise_id INTEGER NOT NULL,
            duration_min INTEGER NOT NULL DEFAULT 0,
            calories_burned INTEGER NOT NULL DEFAULT 0,
            completed_date TEXT NOT NULL,
            completed_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, exercise_id, completed_date)
        );
        CREATE TABLE IF NOT EXISTS food_favorites (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            food_id INTEGER NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, food_id)
        );
        CREATE TABLE IF NOT EXISTS food_diary (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            food_id INTEGER NOT NULL, meal_type TEXT NOT NULL DEFAULT 'Snack',
            log_date TEXT NOT NULL DEFAULT (date('now')), created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS custom_foods (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL, meal TEXT NOT NULL, category TEXT NOT NULL,
            calories INTEGER NOT NULL DEFAULT 0, protein REAL NOT NULL DEFAULT 0,
            carbs REAL NOT NULL DEFAULT 0, fat REAL NOT NULL DEFAULT 0,
            ingredients TEXT DEFAULT '', image_url TEXT DEFAULT '',
            veg INTEGER DEFAULT 1, vegan INTEGER DEFAULT 0,
            allergens TEXT DEFAULT '', goals TEXT DEFAULT 'General Fitness',
            active INTEGER DEFAULT 1, created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
    """)

    def add_col(table, col, decl):
        existing = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if col not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")

    for col, decl in [
        ("fitness_level", "TEXT"),
        ("available_time_min", "INTEGER"),
        ("equipment", "TEXT"),
        ("injuries", "TEXT"),
    ]:
        add_col("users", col, decl)

    # Migrate older project databases: My Orders, status tracking and invoices
    # rely on all these fields. CREATE TABLE IF NOT EXISTS does not upgrade an
    # already-existing table, so add missing columns safely.
    # Some older project databases used order_id instead of id. Add a stable
    # numeric id column and populate it from SQLite rowid without deleting rows.
    order_existing = {r[1] for r in conn.execute("PRAGMA table_info(orders)").fetchall()}
    if "id" not in order_existing:
        conn.execute("ALTER TABLE orders ADD COLUMN id INTEGER")
        conn.execute("UPDATE orders SET id=rowid WHERE id IS NULL")
    for col, decl in [
        ("user_id", "INTEGER DEFAULT 0"),
        ("order_number", "TEXT DEFAULT ''"),
        ("items_json", "TEXT DEFAULT '[]'"),
        ("subtotal", "REAL DEFAULT 0"),
        ("tax", "REAL DEFAULT 0"),
        ("delivery_fee", "REAL DEFAULT 0"),
        ("total", "REAL DEFAULT 0"),
        ("address", "TEXT DEFAULT ''"),
        ("phone", "TEXT DEFAULT ''"),
        ("delivery_slot", "TEXT DEFAULT ''"),
        ("notes", "TEXT DEFAULT ''"),
        ("status", "TEXT DEFAULT 'Confirmed'"),
        ("created_at", "TEXT"),
    ]:
        add_col("orders", col, decl)
    # Upgrade older menu databases without losing existing products.
    add_col("menu_items", "deleted", "INTEGER NOT NULL DEFAULT 0")
    add_col("menu_items", "stock_qty", "INTEGER NOT NULL DEFAULT 50")
    conn.execute("UPDATE menu_items SET stock_qty=50 WHERE stock_qty IS NULL")

    order_cols = {r[1] for r in conn.execute("PRAGMA table_info(orders)").fetchall()}
    if "id" in order_cols:
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_orders_compat_id ON orders(id)")
    conn.execute("UPDATE orders SET created_at=CURRENT_TIMESTAMP WHERE created_at IS NULL OR created_at=''")
    conn.execute("UPDATE orders SET status='Confirmed' WHERE status IS NULL OR status=''")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_orders_user_created ON orders(user_id, created_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_meal_history_user_meal ON meal_history(user_id, meal_type, recommended_at)")

    row = conn.execute("SELECT id FROM users WHERE email=?", ("user@fitfood.com",)).fetchone()
    if not row:
        conn.execute(
            """INSERT INTO users (full_name, email, password_hash, age, gender,
            height_cm, weight_kg, fitness_goal, activity_level, food_preference,
            allergies, disliked_foods, fitness_level, available_time_min,
            equipment, injuries)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            ("Demo User", "user@fitfood.com",
             generate_password_hash("User@123"),
             28, "Female", 165, 62, "Weight Loss", "Moderately Active",
             "Vegetarian", "", "",
             "Intermediate", 30, "Basic home equipment", "")
        )
    # Recover ownership from older database layouts where orders stored an
    # email/customer email instead of user_id. Never assign another person's
    # order to the currently logged-in user.
    order_cols = {r[1] for r in conn.execute("PRAGMA table_info(orders)").fetchall()}
    user_cols = {r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
    email_col = next((c for c in ("user_email", "customer_email", "email") if c in order_cols), None)
    if email_col and "email" in user_cols:
        conn.execute(
            f"UPDATE orders SET user_id=(SELECT users.id FROM users WHERE lower(users.email)=lower(orders.{email_col}) LIMIT 1) "
            f"WHERE COALESCE(user_id,0)=0 AND EXISTS (SELECT 1 FROM users WHERE lower(users.email)=lower(orders.{email_col}))"
        )
    # Older versions sometimes stored the email directly in user_id.
    if "user_id" in order_cols:
        conn.execute("""UPDATE orders SET user_id=(
            SELECT users.id FROM users WHERE lower(users.email)=lower(CAST(orders.user_id AS TEXT)) LIMIT 1)
            WHERE CAST(user_id AS TEXT) LIKE '%@%'""")
    for legacy_owner in ("customer_id", "user", "customer_email"):
        if legacy_owner in order_cols and "email" in user_cols:
            conn.execute(
                f"UPDATE orders SET user_id=(SELECT users.id FROM users WHERE lower(users.email)=lower(CAST(orders.{legacy_owner} AS TEXT)) LIMIT 1) "
                f"WHERE COALESCE(CAST(user_id AS TEXT),'0') IN ('','0') AND EXISTS (SELECT 1 FROM users WHERE lower(users.email)=lower(CAST(orders.{legacy_owner} AS TEXT)))"
            )
    if "customer_id" in order_cols:
        conn.execute("UPDATE orders SET user_id=CAST(customer_id AS INTEGER) WHERE COALESCE(CAST(user_id AS TEXT),'0') IN ('','0') AND CAST(customer_id AS TEXT) GLOB '[0-9]*'")
    # A truly old schema may have stored one user's orders without an owner.
    # Only recover those automatically if the database has exactly one account.
    user_rows = conn.execute("SELECT id FROM users ORDER BY id").fetchall()
    if len(user_rows) == 1:
        conn.execute("UPDATE orders SET user_id=? WHERE COALESCE(user_id,0)=0", (user_rows[0]["id"],))

    # Convert common legacy item columns into the JSON structure used by the
    # invoice and history pages. Existing valid items_json is never overwritten.
    for old_col in ("items", "order_items", "food_items", "products"):
        if old_col in order_cols:
            for old_row in conn.execute(f"SELECT id, {old_col} AS legacy_items, items_json FROM orders").fetchall():
                if (old_row["items_json"] or "[]") not in ("", "[]", "null") or not old_row["legacy_items"]:
                    continue
                raw = old_row["legacy_items"]
                try:
                    parsed = json.loads(raw) if isinstance(raw, str) else raw
                    if isinstance(parsed, list):
                        conn.execute("UPDATE orders SET items_json=? WHERE id=?", (json.dumps(parsed, ensure_ascii=False), old_row["id"]))
                    elif isinstance(parsed, dict):
                        conn.execute("UPDATE orders SET items_json=? WHERE id=?", (json.dumps([parsed], ensure_ascii=False), old_row["id"]))
                except (TypeError, ValueError):
                    # Plain text legacy item name: preserve it as one bill line.
                    conn.execute("UPDATE orders SET items_json=? WHERE id=?", (json.dumps([{"name": str(raw), "qty": 1, "price": 0, "line_total": 0}], ensure_ascii=False), old_row["id"]))

    conn.execute("UPDATE orders SET order_number='FF-' || id WHERE order_number IS NULL OR order_number=''")

    menu_count = conn.execute("SELECT COUNT(*) FROM menu_items").fetchone()[0]
    if menu_count == 0:
        from urllib.parse import quote
        for idx, item in enumerate(CLOUD_KITCHEN_MENU):
            image_url = item.get("image_url") or _cloud_kitchen_image(item.get("name"))
            conn.execute(
                """INSERT INTO menu_items
                (id,name,category,description,price,image_url,calories,protein,carbs,fat,
                 veg,vegan,icon,tags_json,prep_time_min,ingredients,active,deleted,stock_qty)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,0,50)""",
                (item["id"],item["name"],item["category"],item.get("description",""),
                 item["price"],image_url,item.get("calories",0),item.get("protein",0),
                 item.get("carbs",0),item.get("fat",0),int(bool(item.get("veg",True))),
                 int(bool(item.get("vegan",False))),item.get("icon","🍽️"),
                 json.dumps(item.get("tags",[])),item.get("prep_time_min",10),
                 item.get("ingredients","")))

    # Refresh the bundled seed-menu photos to the dish-specific image map.
    # Administrator-added menu items (IDs outside the bundled 101-127 range)
    # keep their own supplied URLs.
    for menu_item in conn.execute("SELECT id,name,image_url FROM menu_items").fetchall():
        old_url = (menu_item["image_url"] or "").lower()
        if 101 <= int(menu_item["id"]) <= 127 or not old_url or "loremflickr" in old_url or old_url.endswith((".gif", ".webp")) or "images.unsplash.com" in old_url:
            conn.execute("UPDATE menu_items SET image_url=? WHERE id=?",
                         (_cloud_kitchen_image(menu_item["name"]), menu_item["id"]))

    # Add the new Paneer Tikka menu product to existing databases as well.
    if not conn.execute("SELECT 1 FROM menu_items WHERE id=127 OR name='Paneer Tikka (6 pcs)'").fetchone():
        pt = next(item for item in CLOUD_KITCHEN_MENU if item["id"] == 127)
        conn.execute(
            """INSERT INTO menu_items
            (id,name,category,description,price,image_url,calories,protein,carbs,fat,
             veg,vegan,icon,tags_json,prep_time_min,ingredients,active)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)""",
            (pt["id"],pt["name"],pt["category"],pt["description"],pt["price"],
             _cloud_kitchen_image(pt["name"]),pt["calories"],pt["protein"],pt.get("carbs",0),
             pt.get("fat",0),1,0,pt["icon"],json.dumps(pt["tags"]),pt["prep_time_min"],pt["ingredients"]))

    admin_row = conn.execute(
        "SELECT id FROM admins WHERE username=?", ("admin@fitfood.com",)
    ).fetchone()
    if not admin_row:
        conn.execute(
            "INSERT INTO admins (username, password_hash) VALUES (?, ?)",
            ("admin@fitfood.com", generate_password_hash("Admin@123"))
        )

    conn.commit()
    conn.close()


# ============================================================
# 🔎 FOOD RECOMMENDATION ENGINE
# ============================================================
def _csv_to_list(s):
    if not s:
        return []
    return [x.strip().lower() for x in s.split(",") if x.strip()]


def _is_food_allowed_for_user(food, user):
    pref = (user.get("food_preference") or "Vegetarian").lower()
    if pref == "vegan" and not food["vegan"]: return False
    if pref == "vegetarian" and not food["veg"]: return False
    user_allergies = set(_csv_to_list(user.get("allergies")))
    for allergen in food.get("allergens", []):
        if allergen.lower() in user_allergies: return False
    disliked = _csv_to_list(user.get("disliked_foods"))
    for d in disliked:
        if d and d in food["name"].lower(): return False
    return True


def _score_food(food, user):
    """Content-based AI ranking using cosine similarity over nutrition + goal features."""
    goal = user.get("fitness_goal") or "General Fitness"
    target_profiles = {
        "Weight Loss": [0.35, 0.55, 0.35, 0.25, 1.0],
        "Muscle Building": [0.65, 0.95, 0.65, 0.45, 1.0],
        "Weight Gain": [0.90, 0.75, 0.80, 0.70, 1.0],
        "Maintain Weight": [0.55, 0.60, 0.55, 0.45, 1.0],
        "General Fitness": [0.50, 0.55, 0.50, 0.40, 1.0],
    }
    target = target_profiles.get(goal, target_profiles["General Fitness"])
    features = [
        min(float(food.get("calories", 0)) / 600.0, 1.0),
        min(float(food.get("protein", 0)) / 40.0, 1.0),
        min(float(food.get("carbs", 0)) / 100.0, 1.0),
        min(float(food.get("fat", 0)) / 35.0, 1.0),
        1.0 if goal in food.get("goals", []) else 0.25,
    ]
    dot = sum(a * b for a, b in zip(features, target))
    norm_a = math.sqrt(sum(a * a for a in features))
    norm_b = math.sqrt(sum(b * b for b in target))
    return dot / (norm_a * norm_b) if norm_a and norm_b else 0.0


def recommend_foods_for_user(user, meal, exclude_ids=None):
    """Return suitable foods ranked for the user's goal and preferences."""
    exclude_ids = {int(x) for x in (exclude_ids or [])}
    candidates = []
    for food in FOOD_DATABASE:
        if food["meal"] != meal:
            continue
        if int(food["id"]) in exclude_ids:
            continue
        if not _is_food_allowed_for_user(food, user):
            continue
        candidates.append(food)
    candidates.sort(key=lambda f: (_score_food(f, user), f["protein"]), reverse=True)
    return candidates


# ============================================================
# 💪 EXERCISE RECOMMENDATION ENGINE
# ============================================================
def _is_exercise_allowed_for_user(exercise, user):
    user_equip = user.get("equipment") or "None (bodyweight only)"
    needed = exercise.get("equipment", "None (bodyweight only)")
    allowed = {"None (bodyweight only)"}
    if user_equip == "Basic home equipment":
        allowed |= {"Basic home equipment"}
    elif user_equip == "Gym access":
        allowed |= {"Basic home equipment", "Gym access"}
    if needed not in allowed: return False

    level = user.get("fitness_level") or "Beginner"
    diff = exercise.get("difficulty", "Beginner")
    if level == "Beginner" and diff in ("Intermediate", "Advanced"): return False
    if level == "Intermediate" and diff == "Advanced": return False

    avail = user.get("available_time_min") or 30
    if exercise.get("duration_min", 30) > avail: return False

    user_injuries = set(_csv_to_list(user.get("injuries")))
    for c in exercise.get("contraindications", []):
        if c.lower() in user_injuries: return False
    return True


def _score_exercise(exercise, user, session_type):
    score = 0
    goal = user.get("fitness_goal") or "General Fitness"
    if goal in exercise.get("goals", []): score += 10
    if goal == "Weight Loss": score += exercise.get("calories_per_min", 4)
    if goal == "Muscle Building" and "Strength" in exercise.get("category", ""): score += 5
    if goal == "Weight Gain" and "Strength" in exercise.get("category", ""): score += 3
    if goal == "General Fitness" and ("Yoga" in exercise.get("category", "") or
                                       "Cardio" in exercise.get("category", "")):
        score += 2
    match = {
        "morning":   ["Cardio", "Mobility"],
        "afternoon": ["Strength", "Cardio"],
        "evening":   ["Cardio", "Strength", "Yoga"],
        "night":     ["Yoga", "Relaxation", "Mobility", "Recovery"],
    }
    if any(tag in exercise.get("category", "") for tag in match.get(session_type, [])):
        score += 5
    return score


def recommend_exercises_for_user(user, session_type, exclude_ids=None):
    exclude_ids = set(exclude_ids or [])
    candidates = []
    for ex in EXERCISE_DATABASE:
        if ex["session"] != session_type: continue
        if ex["id"] in exclude_ids: continue
        if not _is_exercise_allowed_for_user(ex, user): continue
        candidates.append(ex)
    candidates.sort(key=lambda e: (_score_exercise(e, user, session_type),
                                    e.get("calories_per_min", 0)), reverse=True)
    return candidates


# ============================================================
# 🍽️ FOOD CHATBOT LOGIC
# ============================================================
MEAL_KEYWORDS = {
    "morning":   ["breakfast", "morning", "wake", "early"],
    "afternoon": ["lunch", "afternoon", "noon", "midday"],
    "evening":   ["snack", "evening", "4pm", "5pm", "tea time", "post-workout",
                  "after workout", "after gym"],
    "night":     ["dinner", "night", "supper", "bed"],
}


def detect_meal(text, default="morning"):
    t = text.lower()
    for meal, keywords in MEAL_KEYWORDS.items():
        for kw in keywords:
            if kw in t: return meal
    return default


def detect_change_request(text):
    t = text.lower()
    return any(k in t for k in ["another", "change food", "different", "next option",
                                 "something else", "another option", "try again"])


def detect_dislike(text):
    t = text.lower()
    m = re.search(r"(?:i\s+(?:don'?t|do not|dont)\s+like|i\s+hate|no)\s+([a-z\s]+)", t)
    if m:
        food = m.group(1).strip()
        if 2 <= len(food) <= 30: return food
    return None


# ============================================================
# 💪 EXERCISE CHATBOT LOGIC
# ============================================================
EXERCISE_SESSION_KEYWORDS = {
    "morning":   ["morning", "wake up", "start the day", "early workout"],
    "afternoon": ["afternoon", "lunch", "midday workout", "main workout"],
    "evening":   ["evening", "post-workout", "after gym", "afternoon break", "5pm"],
    "night":     ["night", "before bed", "wind down", "relax", "sleep"],
}


def detect_exercise_session(text, default="morning"):
    t = text.lower()
    for session, keywords in EXERCISE_SESSION_KEYWORDS.items():
        for kw in keywords:
            if kw in t: return session
    return default


def detect_injury(text):
    t = text.lower()
    found = []
    for part in ["knee", "back", "shoulder", "wrist", "ankle", "hip", "neck", "shin"]:
        if (f"{part} pain" in t or f"{part} injury" in t or f"hurt my {part}" in t
                or f"{part} hurts" in t or f"sore {part}" in t):
            found.append(part)
    return found


# ============================================================
# 🍱 CLOUD KITCHEN HELPERS
# ============================================================
def _menu_row_to_dict(row):
    item = dict(row)
    try:
        item["tags"] = json.loads(item.pop("tags_json", "[]") or "[]")
    except (TypeError, ValueError):
        item["tags"] = []
    item["veg"] = bool(item.get("veg", 1))
    item["vegan"] = bool(item.get("vegan", 0))
    return item


def _get_menu_items(active_only=True):
    sql = "SELECT * FROM menu_items" + (" WHERE active=1 AND COALESCE(deleted,0)=0" if active_only else " WHERE COALESCE(deleted,0)=0")
    sql += " ORDER BY category, name"
    return [_menu_row_to_dict(r) for r in get_db().execute(sql).fetchall()]


def _menu_by_id(item_id):
    row = get_db().execute(
        "SELECT * FROM menu_items WHERE id=? AND active=1 AND COALESCE(deleted,0)=0", (int(item_id),)
    ).fetchone()
    return _menu_row_to_dict(row) if row else None


def _get_cart():
    cart = session.get("cart") or {}
    return {int(k): int(v) for k, v in cart.items()}


def _save_cart(cart):
    session["cart"] = {str(k): v for k, v in cart.items() if v > 0}
    session.modified = True


def _cart_totals(cart):
    subtotal = 0
    item_count = 0
    for item_id, qty in cart.items():
        item = _menu_by_id(item_id)
        if not item: continue
        subtotal += item["price"] * qty
        item_count += qty

    if item_count == 0:
        delivery = 0
    elif subtotal >= CK_FREE_DELIVERY_THRESHOLD:
        delivery = 0
    else:
        delivery = CK_DELIVERY_FEE

    tax = round(subtotal * CK_GST_RATE, 2) if subtotal else 0
    total = round(subtotal + tax + delivery, 2)

    return {
        "subtotal": subtotal,
        "tax": tax,
        "delivery_fee": delivery,
        "total": total,
        "item_count": item_count,
    }


def _cart_lines(cart):
    lines = []
    for item_id, qty in cart.items():
        item = _menu_by_id(item_id)
        if not item: continue
        lines.append({
            "item": item,
            "qty": qty,
            "line_total": item["price"] * qty,
        })
    return lines


def _get_order_by_number(order_number):
    conn = get_db()
    if str(order_number).startswith("FF-") and str(order_number)[3:].isdigit():
        row = conn.execute("SELECT * FROM orders WHERE id=?", (int(str(order_number)[3:]),)).fetchone()
    else:
        row = conn.execute("SELECT * FROM orders WHERE order_number=? ORDER BY id DESC LIMIT 1",
                           (order_number,)).fetchone()
    return dict(row) if row else None


# ============================================================
# FLASK APP
# ============================================================
app = Flask(__name__)
app.secret_key = SECRET_KEY
app.teardown_appcontext(close_db)


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("signin"))
        return f(*args, **kwargs)
    return wrapper


def current_user():
    if "user_id" not in session:
        return None
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
    return dict(row) if row else None


def _start_user_session(user_id):
    token = secrets.token_urlsafe(24)
    session["user_session_token"] = token
    conn = get_db()
    conn.execute(
        "INSERT INTO user_sessions (session_token,user_id,ip_address,user_agent) VALUES (?,?,?,?)",
        (token,user_id,request.remote_addr or "",(request.headers.get("User-Agent","") or "")[:500]))
    conn.commit()


def _finish_user_session():
    token = session.get("user_session_token")
    if token:
        conn = get_db()
        conn.execute("UPDATE user_sessions SET logout_at=CURRENT_TIMESTAMP,last_seen=CURRENT_TIMESTAMP "
                     "WHERE session_token=? AND logout_at IS NULL",(token,))
        conn.commit()


@app.before_request
def _touch_active_user():
    token = session.get("user_session_token")
    if token and session.get("user_id"):
        conn=get_db()
        conn.execute("UPDATE user_sessions SET last_seen=CURRENT_TIMESTAMP "
                     "WHERE session_token=? AND logout_at IS NULL",(token,))
        conn.commit()


@app.after_request
def _record_user_page_activity(response):
    token=session.get("user_session_token")
    user_id=session.get("user_id")
    if token and user_id and request.endpoint != "static":
        try:
            conn=get_db()
            endpoint=(request.endpoint or request.path or "")[:250]
            conn.execute("INSERT INTO user_activity "
                         "(user_id,session_token,activity,endpoint,method,status_code) VALUES (?,?,?,?,?,?)",
                         (user_id,token,"Visited "+endpoint,endpoint,request.method,response.status_code))
            conn.execute("UPDATE user_sessions SET last_seen=CURRENT_TIMESTAMP "
                         "WHERE session_token=? AND logout_at IS NULL",(token,))
            conn.commit()
        except Exception:
            pass
    return response


@app.context_processor
def inject_cart_count():
    try:
        cart = session.get("cart") or {}
        count = sum(int(v) for v in cart.values())
    except Exception:
        count = 0
    return {"cart_count": count, "current_user": current_user()}


# ============================================================
# 🖼️ TEMPLATES
# ============================================================
CSS = """
:root{
  --green:#4a9d6b; --green-dark:#357a51; --green-light:#a8d5b8;
  --green-bg:#eef8f1; --cream:#faf8f2; --warm:#fffdf7;
  --orange:#e6a23c; --orange-dark:#c98820; --orange-bg:#fdf6e8;
  --pink:#d97a91; --pink-dark:#b86377; --pink-bg:#fdeef2;
  --text:#1f2d24; --text-soft:#4e5e54; --muted:#8b978f;
  --border:#e4eadf; --card:#ffffff;
  --danger:#d9534f; --info:#5a9bd4;
  --radius:20px; --radius-sm:12px; --radius-pill:999px;
  --shadow-sm:0 2px 8px rgba(31,45,36,.05);
  --shadow:0 8px 26px rgba(31,45,36,.07);
  --shadow-lg:0 20px 50px rgba(31,45,36,.10);
  --font: 'Inter','Segoe UI',system-ui,-apple-system,sans-serif;
}
*{box-sizing:border-box;margin:0;padding:0}
html{scroll-behavior:smooth}
body{font-family:var(--font);color:var(--text);background:var(--cream);
  font-size:16px;line-height:1.6;-webkit-font-smoothing:antialiased}
h1,h2,h3,h4{font-weight:800;letter-spacing:-.02em;color:var(--text);line-height:1.2}
h1{font-size:2.6rem}h2{font-size:2rem}h3{font-size:1.25rem}h4{font-size:1.05rem}
a{color:var(--green-dark);text-decoration:none;transition:color .2s}
a:hover{color:var(--green)}
p{margin:0 0 12px}
img{max-width:100%;display:block}
.container{max-width:1180px;margin:0 auto;padding:0 24px}
.center{text-align:center}
.muted{color:var(--muted)}
.hint{color:var(--muted);font-size:.9rem}

.nav{position:sticky;top:0;z-index:100;background:rgba(255,253,247,.9);
  backdrop-filter:saturate(180%) blur(14px);border-bottom:1px solid var(--border)}
.nav-inner{max-width:1180px;margin:0 auto;padding:16px 24px;display:flex;
  align-items:center;gap:20px;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:10px;font-weight:800;font-size:1.15rem}
.brand-mark{width:42px;height:42px;border-radius:14px;
  background:linear-gradient(135deg,#6fbf8b,#4a9d6b);display:inline-flex;
  align-items:center;justify-content:center;font-size:1.3rem;color:#fff;
  box-shadow:0 8px 20px rgba(74,157,107,.35)}
.brand-name{color:var(--text)}
.brand-dot{color:var(--orange)}
.nav-links{display:flex;gap:6px;margin-left:12px;flex-wrap:wrap}
.nav-links a{padding:8px 14px;border-radius:var(--radius-pill);
  color:var(--text-soft);font-weight:600;font-size:.95rem}
.nav-links a:hover{background:var(--green-bg);color:var(--green-dark)}
.nav-actions{margin-left:auto;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.cart-link{position:relative;display:inline-flex;align-items:center;gap:6px}
.cart-badge{display:inline-flex;align-items:center;justify-content:center;
  min-width:22px;height:22px;border-radius:999px;background:var(--pink);
  color:#fff;font-size:.75rem;font-weight:800;padding:0 6px}

.btn{display:inline-flex;align-items:center;gap:8px;justify-content:center;
  padding:12px 22px;border-radius:var(--radius-pill);border:2px solid transparent;
  font-weight:700;font-size:.98rem;cursor:pointer;text-decoration:none;
  transition:transform .15s,box-shadow .2s,background .2s,border-color .2s;
  font-family:inherit;line-height:1.1;user-select:none}
.btn:hover{transform:translateY(-2px)}
.btn-primary{background:var(--green);color:#fff;
  box-shadow:0 10px 22px rgba(74,157,107,.35)}
.btn-primary:hover{background:var(--green-dark);color:#fff;
  box-shadow:0 12px 26px rgba(53,122,81,.4)}
.btn-orange{background:var(--orange);color:#fff;
  box-shadow:0 10px 22px rgba(230,162,60,.35)}
.btn-orange:hover{background:var(--orange-dark);color:#fff;
  box-shadow:0 12px 26px rgba(201,136,32,.42)}
.btn-pink{background:var(--pink);color:#fff;
  box-shadow:0 10px 22px rgba(217,122,145,.35)}
.btn-pink:hover{background:var(--pink-dark);color:#fff;
  box-shadow:0 12px 26px rgba(184,99,119,.42)}
.btn-outline{background:#fff;color:var(--green-dark);border-color:var(--green-light)}
.btn-outline:hover{background:var(--green-bg);border-color:var(--green)}
.btn-outline-orange{background:#fff;color:var(--orange-dark);border-color:#f0d9a6}
.btn-outline-orange:hover{background:var(--orange-bg);border-color:var(--orange)}
.btn-outline-pink{background:#fff;color:var(--pink-dark);border-color:#f0c0cb}
.btn-outline-pink:hover{background:var(--pink-bg);border-color:var(--pink)}
.btn-ghost{background:transparent;color:var(--text-soft)}
.btn-ghost:hover{background:var(--green-bg);color:var(--green-dark)}
.btn-block{width:100%}
.btn-lg{padding:16px 28px;font-size:1.05rem}
.btn-sm{padding:8px 16px;font-size:.9rem}
.btn:disabled{opacity:.55;cursor:not-allowed;transform:none}

.card{background:var(--card);border:1px solid var(--border);
  border-radius:var(--radius);padding:26px;box-shadow:var(--shadow-sm);
  transition:transform .22s,box-shadow .22s}
.card:hover{box-shadow:var(--shadow)}
.card-grid{display:grid;gap:22px;
  grid-template-columns:repeat(auto-fit,minmax(280px,1fr))}

.form-card{background:#fff;border:1px solid var(--border);border-radius:var(--radius);
  padding:36px;box-shadow:var(--shadow);max-width:640px;margin:40px auto}
label{display:block;margin:16px 0 6px;font-weight:700;font-size:.95rem;color:var(--text)}
input,select,textarea{width:100%;padding:13px 16px;font-size:1rem;
  font-family:inherit;color:var(--text);background:var(--warm);
  border:2px solid var(--border);border-radius:var(--radius-sm);
  transition:border-color .15s,box-shadow .15s}
input:focus,select:focus,textarea:focus{outline:none;border-color:var(--green);
  box-shadow:0 0 0 4px rgba(74,157,107,.12);background:#fff}
input::placeholder,textarea::placeholder{color:#b6bfb9}
.row-2{display:grid;grid-template-columns:1fr 1fr;gap:16px}
@media(max-width:560px){.row-2{grid-template-columns:1fr}}
.section-head{margin:36px 0 12px;padding:10px 16px;background:var(--green-bg);
  border-left:4px solid var(--green);border-radius:10px;font-weight:800;
  color:var(--green-dark);font-size:.95rem}

.flashes{max-width:1180px;margin:14px auto 0;padding:0 24px}
.flash{padding:14px 20px;border-radius:14px;margin-bottom:10px;
  border:1px solid;font-weight:600;font-size:.95rem}
.flash-success{background:#e9f7ee;border-color:#bfe3cb;color:var(--green-dark)}
.flash-error{background:#fdecec;border-color:#f0b9b9;color:var(--danger)}
.flash-info{background:#eaf2fb;border-color:#c9dcf1;color:#356ea3}
.flash-warning{background:#fff8e6;border-color:#f0d9a6;color:#7a5a13}

.hero{padding:80px 0 60px;
  background:
    radial-gradient(circle at 10% 10%,#eef8f1 0%,transparent 45%),
    radial-gradient(circle at 90% 90%,#fdf2e0 0%,transparent 45%),
    linear-gradient(135deg,#fdfefb,#f6fbf7)}
.hero-grid{display:grid;grid-template-columns:1.1fr .9fr;gap:44px;align-items:center}
.hero h1{font-size:3.2rem;line-height:1.1}
.hero h1 .accent{color:var(--green)}
.hero h1 .accent-orange{color:var(--orange)}
.hero .lead{font-size:1.18rem;color:var(--text-soft);max-width:520px;margin:16px 0 26px}
.hero-actions{display:flex;gap:14px;flex-wrap:wrap}
.hero-art{background:linear-gradient(135deg,#dff0e4,#fdf2e0);
  border-radius:32px;padding:40px;display:flex;align-items:center;justify-content:center;
  font-size:9rem;box-shadow:var(--shadow-lg);position:relative;overflow:hidden}
.hero-art::after{content:"";position:absolute;right:-60px;top:-60px;width:200px;
  height:200px;border-radius:50%;background:radial-gradient(circle,#a8d5b8aa,transparent 70%)}
@media(max-width:900px){.hero-grid{grid-template-columns:1fr;text-align:center}
  .hero .lead{margin-left:auto;margin-right:auto}.hero-art{font-size:6rem;padding:30px}}

.feature-icon{width:64px;height:64px;border-radius:18px;font-size:1.9rem;
  background:linear-gradient(135deg,#dff0e4,#eef8f1);display:inline-flex;
  align-items:center;justify-content:center;margin-bottom:16px}
.feature-icon.orange{background:linear-gradient(135deg,#fdf2e0,#fbe9c8)}
.feature-icon.pink{background:linear-gradient(135deg,#fdeef2,#fbdce4)}

.dash-header{display:flex;justify-content:space-between;align-items:flex-start;
  gap:20px;flex-wrap:wrap;margin-bottom:24px}
.profile-chips{display:flex;flex-wrap:wrap;gap:10px;margin-top:10px}
.chip{padding:7px 14px;background:#fff;border:1px solid var(--border);
  border-radius:var(--radius-pill);font-size:.85rem;font-weight:600;
  color:var(--text-soft);display:inline-flex;align-items:center;gap:6px}
.chip-strong{background:var(--green-bg);color:var(--green-dark);
  border-color:var(--green-light)}
.chip-orange{background:var(--orange-bg);color:var(--orange-dark);
  border-color:#f0d9a6}
.chip-pink{background:var(--pink-bg);color:var(--pink-dark);
  border-color:#f0c0cb}

.meal-grid{display:grid;gap:20px;margin-top:8px;
  grid-template-columns:repeat(auto-fit,minmax(220px,1fr))}
.meal-card{background:linear-gradient(160deg,#fff,#fdf9f3);
  border:2px solid var(--border);border-radius:var(--radius);padding:26px;
  cursor:pointer;transition:all .25s;text-align:center;text-decoration:none;
  color:inherit;display:block}
.meal-card:hover{border-color:var(--green-light);
  box-shadow:0 14px 34px rgba(74,157,107,.15);transform:translateY(-4px)}
.meal-card.exercise:hover{border-color:#f0d9a6;
  box-shadow:0 14px 34px rgba(230,162,60,.15)}
.meal-card.kitchen:hover{border-color:#f0c0cb;
  box-shadow:0 14px 34px rgba(217,122,145,.15)}
.meal-emoji{font-size:3rem;line-height:1;margin-bottom:10px}
.meal-name{font-weight:800;font-size:1.15rem}
.meal-sub{color:var(--muted);font-size:.9rem;margin-top:4px}

.food-card{background:#fff;border:1px solid var(--border);
  border-radius:var(--radius);padding:26px;margin:14px 0;box-shadow:var(--shadow)}
.food-header{display:flex;gap:16px;align-items:flex-start;margin-bottom:14px}
.food-icon{font-size:2.6rem;flex-shrink:0}
.food-name{font-size:1.35rem;font-weight:800;margin:0 0 4px}
.food-cat{color:var(--muted);font-size:.9rem;font-weight:600;text-transform:uppercase;
  letter-spacing:.5px}
.nutri-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:16px 0}
.nutri{padding:12px;background:var(--green-bg);border-radius:14px;text-align:center}
.nutri.orange{background:var(--orange-bg)}
.nutri.pink{background:var(--pink-bg)}
.nutri-val{font-size:1.25rem;font-weight:800;color:var(--green-dark)}
.nutri.orange .nutri-val{color:var(--orange-dark)}
.nutri.pink .nutri-val{color:var(--pink-dark)}
.nutri-lbl{font-size:.75rem;text-transform:uppercase;letter-spacing:.5px;
  color:var(--text-soft);font-weight:700;margin-top:2px}
.food-meta p{margin:6px 0;font-size:.97rem;line-height:1.6}
.food-meta strong{color:var(--text)}
.food-actions{display:flex;gap:12px;margin-top:18px;flex-wrap:wrap}

.chat-shell{background:#fff;border:1px solid var(--border);
  border-radius:var(--radius);box-shadow:var(--shadow);overflow:hidden}
.chat-header{display:flex;justify-content:space-between;align-items:center;
  padding:20px 26px;background:linear-gradient(135deg,#eef8f1,#fdf2e0);
  border-bottom:1px solid var(--border);flex-wrap:wrap;gap:12px}
.chat-shell.exercise .chat-header{background:linear-gradient(135deg,#fdf2e0,#fce8d0)}
.chat-title{font-weight:800;font-size:1.15rem}
.chat-area{padding:24px;height:min(58vh,540px);overflow-y:auto;
  background:linear-gradient(180deg,#fdfefb,#f8fbf6);scroll-behavior:smooth}
.msg{display:flex;gap:12px;margin:12px 0;align-items:flex-end}
.msg.user{justify-content:flex-end}
.bubble{max-width:78%;padding:14px 20px;border-radius:20px;line-height:1.55;
  font-size:1rem;box-shadow:var(--shadow-sm);word-wrap:break-word}
.msg.bot .bubble{background:#fff;border:1px solid var(--border);
  border-bottom-left-radius:6px}
.msg.user .bubble{background:linear-gradient(135deg,#4a9d6b,#357a51);color:#fff;
  border-bottom-right-radius:6px}
.chat-shell.exercise .msg.user .bubble{background:linear-gradient(135deg,#e6a23c,#c98820)}
.avatar{font-size:1.6rem;flex-shrink:0}
.chat-input{display:flex;gap:12px;padding:18px 22px;border-top:1px solid var(--border);
  background:#fff}
.chat-input input{flex:1;border-radius:var(--radius-pill);padding:14px 20px}
.chat-input .btn{border-radius:var(--radius-pill);padding:14px 24px}
.quick-chips{display:flex;flex-wrap:wrap;gap:8px;padding:14px 22px;
  background:#fdfbf6;border-top:1px solid var(--border)}
.quick-chip{background:#fff;border:1.5px solid var(--green-light);
  color:var(--green-dark);padding:8px 16px;border-radius:var(--radius-pill);
  font-size:.88rem;font-weight:600;cursor:pointer;font-family:inherit;
  transition:all .18s}
.quick-chip:hover{background:var(--green-bg);border-color:var(--green)}
.chat-shell.exercise .quick-chip{border-color:#f0d9a6;color:var(--orange-dark)}
.chat-shell.exercise .quick-chip:hover{background:var(--orange-bg);border-color:var(--orange)}

.disclaimer{background:#fff8e6;border:1px solid #f0d9a6;border-radius:14px;
  padding:14px 18px;font-size:.92rem;color:#7a5a13;margin:18px 0;line-height:1.55}

/* ============ CLOUD KITCHEN ============ */
.ck-hero{padding:60px 0 40px;
  background:
    radial-gradient(circle at 15% 30%, #fdeef2 0%, transparent 45%),
    radial-gradient(circle at 85% 70%, #fdf2e0 0%, transparent 45%),
    linear-gradient(135deg,#fff8fa,#fdf6e8)}
.ck-hero-grid{display:grid;grid-template-columns:1.1fr .9fr;gap:36px;align-items:center}
.ck-hero h1{font-size:2.8rem;line-height:1.15}
.ck-hero h1 .accent{color:var(--pink)}
.ck-hero .lead{font-size:1.15rem;color:var(--text-soft);max-width:520px;margin:14px 0 22px}
.ck-hero-art{background:linear-gradient(135deg,#fdeef2,#fdf2e0);
  border-radius:28px;padding:32px;display:flex;align-items:center;justify-content:center;
  font-size:7rem;box-shadow:var(--shadow-lg);position:relative;overflow:hidden}
.ck-hero-art::after{content:"";position:absolute;right:-50px;top:-50px;
  width:180px;height:180px;border-radius:50%;
  background:radial-gradient(circle,#f4b3c7aa,transparent 70%)}
@media(max-width:900px){.ck-hero-grid{grid-template-columns:1fr;text-align:center}
  .ck-hero .lead{margin-left:auto;margin-right:auto}.ck-hero-art{font-size:5rem;padding:24px}}

.ck-filters{display:flex;flex-wrap:wrap;gap:10px;align-items:center;
  margin:24px 0;padding:14px 18px;background:#fff;border:1px solid var(--border);
  border-radius:var(--radius-pill);box-shadow:var(--shadow-sm)}
.ck-cat{padding:8px 18px;border-radius:var(--radius-pill);
  border:2px solid var(--border);background:#fff;color:var(--text-soft);
  font-weight:700;font-size:.9rem;cursor:pointer;font-family:inherit;
  transition:all .18s;text-decoration:none;display:inline-block}
.ck-cat:hover{border-color:#f0c0cb;background:var(--pink-bg)}
.ck-cat.active{background:var(--pink);color:#fff;border-color:var(--pink);
  box-shadow:0 6px 16px rgba(217,122,145,.35)}
.ck-search{margin-left:auto;min-width:220px;flex:1}
.ck-search input{padding:10px 16px;border-radius:var(--radius-pill)}
@media(max-width:640px){.ck-search{margin-left:0;min-width:100%}}

.ck-grid{display:grid;gap:22px;
  grid-template-columns:repeat(auto-fill,minmax(260px,1fr))}
.ck-card{background:#fff;border:1px solid var(--border);border-radius:var(--radius);
  overflow:hidden;box-shadow:var(--shadow-sm);transition:transform .2s,box-shadow .2s;
  display:flex;flex-direction:column}
.ck-card:hover{transform:translateY(-4px);box-shadow:var(--shadow)}
.ck-thumb{height:150px;display:flex;align-items:center;justify-content:center;
  font-size:4.5rem;position:relative;overflow:hidden;
  background:linear-gradient(135deg,#fdeef2,#fdf2e0)}
.ck-thumb.g1{background:linear-gradient(135deg,#fdeef2,#fbdce4)}
.ck-thumb.g2{background:linear-gradient(135deg,#fdf2e0,#fce8d0)}
.ck-thumb.g3{background:linear-gradient(135deg,#eef8f1,#dff0e4)}
.ck-thumb.g4{background:linear-gradient(135deg,#eaf2fb,#dbe8f7)}
.ck-thumb img{width:100%;height:100%;object-fit:cover;position:absolute;inset:0}
.ck-thumb .emoji{position:relative;z-index:1}
.ck-thumb .emoji.behind{position:absolute;inset:0;display:flex;align-items:center;
  justify-content:center}
.ck-badges{position:absolute;top:10px;left:10px;display:flex;gap:6px;flex-wrap:wrap;
  z-index:2}
.ck-badge{padding:3px 10px;border-radius:999px;background:rgba(255,255,255,.92);
  font-size:.72rem;font-weight:800;letter-spacing:.2px;color:var(--text)}
.ck-badge.veg{color:var(--green-dark)}
.ck-badge.nonveg{color:#b13a3a}
.ck-badge.vegan{color:#357a51}
.ck-body{padding:18px 20px 20px;display:flex;flex-direction:column;flex:1}
.ck-name{font-weight:800;font-size:1.1rem;margin:0 0 6px}
.ck-desc{color:var(--text-soft);font-size:.92rem;line-height:1.5;margin:0 0 12px;
  flex:1}
.ck-meta{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px}
.ck-pill{padding:4px 10px;background:var(--green-bg);color:var(--green-dark);
  border-radius:999px;font-size:.78rem;font-weight:700}
.ck-pill.pink{background:var(--pink-bg);color:var(--pink-dark)}
.ck-pill.orange{background:var(--orange-bg);color:var(--orange-dark)}
.ck-footer{display:flex;justify-content:space-between;align-items:center;gap:10px;
  margin-top:auto;padding-top:12px;border-top:1px dashed var(--border)}
.ck-price{font-size:1.3rem;font-weight:800;color:var(--text)}
.ck-price small{font-size:.75rem;color:var(--muted);font-weight:600;margin-left:2px}

.ck-cart-float{position:fixed;right:24px;bottom:24px;z-index:900;
  display:none;align-items:center;gap:12px;padding:14px 22px;
  background:var(--pink);color:#fff;border-radius:999px;text-decoration:none;
  font-weight:800;box-shadow:0 14px 34px rgba(217,122,145,.45);
  transition:transform .2s,box-shadow .2s}
.ck-cart-float:hover{transform:translateY(-3px);color:#fff;
  box-shadow:0 18px 40px rgba(217,122,145,.55)}
.ck-cart-float .ck-count{background:#fff;color:var(--pink);
  border-radius:999px;padding:2px 10px;font-weight:900}
.ck-cart-float.show{display:flex}

.ck-cart-table{width:100%;border-collapse:separate;border-spacing:0;
  background:#fff;border:1px solid var(--border);border-radius:var(--radius);
  overflow:hidden;box-shadow:var(--shadow-sm)}
.ck-cart-table th, .ck-cart-table td{padding:14px 16px;
  border-bottom:1px solid var(--border);text-align:left;font-size:.95rem}
.ck-cart-table th{background:#f6fbf7;font-weight:800;font-size:.85rem;
  text-transform:uppercase;letter-spacing:.4px;color:var(--text-soft)}
.ck-cart-table tr:last-child td{border-bottom:none}
.ck-qty{display:inline-flex;align-items:center;gap:8px;
  background:#fff;border:2px solid var(--border);border-radius:999px;
  padding:4px 8px}
.ck-qty button{width:26px;height:26px;border-radius:50%;border:none;
  background:var(--green-bg);color:var(--green-dark);font-size:1rem;
  font-weight:800;cursor:pointer;font-family:inherit;line-height:1;
  display:inline-flex;align-items:center;justify-content:center}
.ck-qty button:hover{background:var(--green-light)}
.ck-qty span{font-weight:800;min-width:20px;text-align:center}
.ck-summary{background:#fff;border:1px solid var(--border);
  border-radius:var(--radius);padding:24px;box-shadow:var(--shadow-sm);margin-top:20px}
.ck-summary .row{display:flex;justify-content:space-between;padding:8px 0;
  font-size:1rem}
.ck-summary .row.total{font-weight:800;font-size:1.25rem;
  border-top:2px solid var(--border);margin-top:8px;padding-top:14px;
  color:var(--pink-dark)}

.ck-order-card{background:#fff;border:1px solid var(--border);
  border-radius:var(--radius);padding:22px;margin-bottom:16px;
  box-shadow:var(--shadow-sm);border-left:5px solid var(--pink)}
.ck-order-head{display:flex;justify-content:space-between;align-items:center;
  flex-wrap:wrap;gap:12px;margin-bottom:12px}
.ck-order-number{font-weight:800;font-size:1.05rem}
.ck-order-items{list-style:none;padding:0;margin:8px 0}
.ck-order-items li{padding:6px 0;font-size:.95rem;color:var(--text-soft);
  border-bottom:1px dashed var(--border)}
.ck-order-items li:last-child{border-bottom:none}
.ck-empty{text-align:center;padding:60px 20px;background:#fff;
  border:2px dashed var(--border);border-radius:var(--radius);color:var(--muted)}
.ck-empty .big{font-size:4rem;line-height:1;margin-bottom:12px}

/* ============ ORDER BILL / INVOICE ============ */
.bill-wrap{max-width:820px;margin:40px auto;padding:0 20px}
.bill{background:#fff;border:1px solid var(--border);border-radius:var(--radius);
  padding:40px;box-shadow:var(--shadow-lg);position:relative}
.bill::before{content:"";position:absolute;top:0;left:0;right:0;height:8px;
  background:linear-gradient(90deg,#d97a91,#e6a23c,#4a9d6b);border-radius:20px 20px 0 0}
.bill-header{display:flex;justify-content:space-between;flex-wrap:wrap;gap:16px;
  padding-bottom:20px;border-bottom:2px dashed var(--border);margin-bottom:24px}
.bill-brand{display:flex;align-items:center;gap:12px}
.bill-brand .mark{width:56px;height:56px;border-radius:16px;font-size:1.6rem;
  background:linear-gradient(135deg,#6fbf8b,#4a9d6b);color:#fff;
  display:inline-flex;align-items:center;justify-content:center;
  box-shadow:0 8px 20px rgba(74,157,107,.35)}
.bill-brand h2{margin:0;font-size:1.35rem}
.bill-brand small{color:var(--muted);font-size:.9rem}
.bill-meta{text-align:right}
.bill-meta .title{font-size:1.15rem;font-weight:800;color:var(--pink-dark);
  text-transform:uppercase;letter-spacing:1px}
.bill-meta .num{font-family:"Courier New",monospace;font-weight:800;
  font-size:1.05rem;margin-top:6px}
.bill-meta .date{color:var(--muted);font-size:.9rem}

.bill-cols{display:grid;grid-template-columns:1fr 1fr;gap:24px;margin-bottom:26px}
@media(max-width:640px){.bill-cols{grid-template-columns:1fr}}
.bill-col h4{font-size:.85rem;text-transform:uppercase;letter-spacing:.5px;
  color:var(--muted);margin-bottom:8px}
.bill-col p{margin:3px 0;font-size:.97rem;line-height:1.6}
.bill-col strong{color:var(--text)}

.bill-table{width:100%;border-collapse:collapse;margin-bottom:22px}
.bill-table th{background:#f6fbf7;text-align:left;padding:12px 14px;
  font-size:.82rem;text-transform:uppercase;letter-spacing:.5px;
  color:var(--text-soft);border-bottom:2px solid var(--border)}
.bill-table td{padding:12px 14px;border-bottom:1px solid var(--border);
  font-size:.97rem;vertical-align:top}
.bill-table tr:last-child td{border-bottom:none}
.bill-table .num{text-align:right;font-weight:700}
.bill-table .center{text-align:center}

.bill-totals{margin-left:auto;max-width:320px;width:100%}
.bill-totals .row{display:flex;justify-content:space-between;padding:8px 0;
  font-size:1rem}
.bill-totals .row.grand{border-top:2px solid var(--text);
  margin-top:10px;padding-top:14px;font-weight:800;font-size:1.3rem;
  color:var(--pink-dark)}

.bill-note{background:#fff8e6;border:1px dashed #f0d9a6;border-radius:12px;
  padding:14px 18px;font-size:.92rem;color:#7a5a13;margin-top:22px;
  line-height:1.6}
.bill-thanks{text-align:center;margin-top:26px;padding-top:22px;
  border-top:2px dashed var(--border);font-weight:700;color:var(--green-dark)}

.bill-actions{display:flex;gap:12px;justify-content:center;flex-wrap:wrap;
  margin-top:24px}

.success-banner{background:linear-gradient(135deg,#dff0e4,#e9f7ee);
  border:2px solid var(--green);border-radius:var(--radius);
  padding:24px 28px;margin-bottom:24px;display:flex;gap:18px;align-items:center;
  flex-wrap:wrap}
.success-banner .icon{font-size:3rem;line-height:1}
.success-banner h2{margin:0;color:var(--green-dark);font-size:1.4rem}
.success-banner p{margin:4px 0 0;color:var(--text-soft)}

@media print {
  .nav, footer, .bill-actions, .flashes, .ck-cart-float { display: none !important; }
  body { background: #fff; }
  .bill { box-shadow: none; border: 1px solid #ccc; }
  .bill-wrap { margin: 0; padding: 0; }
}

footer{background:#1f2d24;color:#cfe0d3;margin-top:80px;padding:48px 0 24px}
.footer-grid{display:grid;gap:32px;
  grid-template-columns:repeat(auto-fit,minmax(220px,1fr));
  max-width:1180px;margin:0 auto;padding:0 24px}
footer h4{color:#fff;margin-bottom:14px;font-size:1.05rem}
footer a{color:#a8c8b4;display:block;padding:4px 0;font-size:.95rem}
footer a:hover{color:#fff}
.footer-bottom{text-align:center;margin-top:34px;padding-top:22px;
  border-top:1px solid #35473c;color:#8b978f;font-size:.9rem;
  max-width:1180px;margin-left:auto;margin-right:auto}

@media(max-width:760px){
  h1{font-size:2rem}h2{font-size:1.55rem}
  .nav-links{display:none}
  .hero h1{font-size:2.2rem}
  .ck-hero h1{font-size:2rem}
  .nutri-grid{grid-template-columns:repeat(2,1fr)}
  .form-card{padding:24px;margin:24px 16px}
  .ck-cart-table th:nth-child(3), .ck-cart-table td:nth-child(3){display:none}
  .bill{padding:24px}
}
"""

CSS += """
/* FitFood refreshed visual identity: calm nutrition-focused greens and warm neutrals */
:root{--green:#26745b;--green-dark:#174d3d;--green-light:#b8d9c8;--green-bg:#eaf4ee;--cream:#f5f7f3;--warm:#ffffff;--orange:#d88b43;--orange-dark:#a96323;--orange-bg:#fff3e5;--pink:#d97963;--pink-dark:#a94e3d;--pink-bg:#fff0ec;--text:#1d3028;--text-soft:#52655b;--muted:#819087;--border:#e1e9e3;--card:#fff;--shadow:0 10px 28px rgba(25,65,48,.08);--shadow-lg:0 20px 55px rgba(25,65,48,.12)}
body{background:#f5f7f3;color:var(--text)}
.nav{background:rgba(255,255,255,.96);border-bottom:1px solid #e3ebe5;box-shadow:0 4px 18px rgba(24,60,44,.045)}
.nav-inner{max-width:1320px;min-height:78px;padding:12px 26px;gap:16px}
.brand{font-size:1.28rem;letter-spacing:-.04em}.brand-mark{background:linear-gradient(145deg,#398b6b,#1d5c46);border-radius:13px}
.nav-links{gap:3px;margin-left:12px}.nav-links a{font-size:.88rem;padding:9px 11px;color:#4d6258;border-radius:9px}.nav-links a:hover{background:#eaf4ee;color:#174d3d}
.nav-actions .btn{font-size:.86rem;padding:10px 15px}
.hero{background:linear-gradient(120deg,#edf5ef 0%,#f8f7f0 54%,#fff4e9 100%);padding:76px 0 62px}
.hero h1{font-size:clamp(2.25rem,4.5vw,3.65rem);letter-spacing:-.055em}.hero h1 .accent{color:#26745b}.hero .lead{color:#53675c}
.hero-art{background:linear-gradient(135deg,#d9ebdf,#f6e8d4);border-radius:28px}
.container{max-width:1240px}.card,.food-card,.form-card{border-color:#e3ebe5;box-shadow:0 8px 25px rgba(25,65,48,.055)}
.card{border-radius:18px}.section-head{background:#eaf4ee;border-left-color:#26745b;color:#174d3d}
.btn-primary{background:#26745b;box-shadow:0 7px 17px rgba(38,116,91,.2)}.btn-primary:hover{background:#174d3d}
.btn-pink{background:#c86f59;box-shadow:0 7px 17px rgba(200,111,89,.18)}.btn-pink:hover{background:#a94e3d}
.ck-hero{background:linear-gradient(115deg,#eaf4ee,#f7f4e9 58%,#fff0e8);padding:58px 0 48px}
.ck-hero h1{font-size:clamp(2rem,4vw,3.25rem);letter-spacing:-.05em}.ck-hero .lead{max-width:600px;color:#53675d}
.ck-hero-art{min-height:230px;border-radius:26px;background:linear-gradient(135deg,#d8eadf,#f4e2cf);display:grid;place-items:center;font-size:7rem;box-shadow:var(--shadow)}
.ck-card{border:1px solid #e2e9e3;border-radius:18px;overflow:hidden;background:#fff;box-shadow:0 7px 24px rgba(22,62,44,.07);transition:transform .2s,box-shadow .2s}.ck-card:hover{transform:translateY(-4px);box-shadow:0 15px 32px rgba(22,62,44,.12)}
.ck-thumb{height:205px;position:relative;overflow:hidden;background:#e9eee9}.ck-thumb img{width:100%;height:100%;object-fit:cover;position:absolute;inset:0;z-index:0;transition:transform .35s}.ck-card:hover .ck-thumb img{transform:scale(1.035)}.ck-thumb .emoji.behind{display:none}
.ck-body{padding:18px 19px 19px}.ck-name{font-size:1.08rem;color:#21372d}.ck-desc{min-height:44px;color:#718078}.ck-pill{background:#eaf4ee;color:#28644e}.ck-pill.orange{background:#fff3e5;color:#9b622d}.ck-pill.pink{background:#fff0ec;color:#a94e3d}
.ck-cat{border:1px solid #dce7df;background:#fff;color:#50665a;padding:9px 15px;border-radius:999px;font-weight:650}.ck-cat.active,.ck-cat:hover{background:#26745b;color:#fff;border-color:#26745b}.ck-search input{background:#fff}
footer{background:#183e32;color:#e6f0e9}footer h4{color:#fff}footer a{color:#c8ddd0}footer p{color:#c1d2c7}.footer-bottom{border-top:1px solid rgba(255,255,255,.16)}
@media(max-width:900px){.nav-inner{gap:8px}.nav-links{order:3;width:100%;margin:0;overflow-x:auto;flex-wrap:nowrap;padding:4px 0 7px}.nav-links a{white-space:nowrap}.nav-actions{margin-left:auto}.ck-hero{padding:42px 0}}
@media(max-width:560px){.nav-inner{padding:10px 15px}.nav-actions .btn{padding:8px 10px}.hero{padding:48px 0 38px}.container{padding-left:16px;padding-right:16px}.ck-thumb{height:190px}}
.hero-art{min-height:360px;overflow:hidden;border-radius:30px;box-shadow:0 22px 55px rgba(27,68,48,.16);position:relative;padding:0!important;display:block!important}
.hero-art img{display:block;width:100%;height:100%;min-height:360px;object-fit:cover;border-radius:30px}
.ck-hero-art{overflow:hidden;padding:0!important}
.ck-hero-art img{display:block;width:100%;height:100%;object-fit:cover}
"""

BASE_HTML = """
<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{% block title %}FitFood{% endblock %}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>""" + CSS + """</style>
</head><body>

<nav class="nav">
  <div class="nav-inner">
    <a href="{{ url_for('home') }}" class="brand">
      <span class="brand-mark">🌿</span>
      <span class="brand-name">Fit<span class="brand-dot">.</span>Food</span>
    </a>
    <div class="nav-links">
      <a href="{{ url_for('home') }}">Home</a>
      {% if session.get('user_id') %}
        <a href="{{ url_for('dashboard') }}">My Dashboard</a>
        <a href="{{ url_for('food_library') }}">Food Library</a>
        <a href="{{ url_for('diet_plans') }}">Diet Plans</a>
        <a href="{{ url_for('fitfood_diary') }}">Food Diary</a>
        <a href="{{ url_for('exercise_assistant') }}">Exercise</a>
        <a href="{{ url_for('cloud_kitchen') }}">Cloud Kitchen</a>
        <a href="{{ url_for('ck_orders') }}">My Orders</a>
      {% else %}
        <a href="{{ url_for('home') }}#features">How It Works</a>
        <a href="{{ url_for('home') }}#chatbot-info">Food Assistant</a>
        <a href="{{ url_for('home') }}#exercise-info">Exercise</a>
        <a href="{{ url_for('cloud_kitchen') }}">Cloud Kitchen</a>
      {% endif %}
      <a href="{{ url_for('home') }}#contact">Contact</a>
    </div>
    <div class="nav-actions">
      {% if session.get('user_id') %}
        <a class="btn btn-ghost btn-sm cart-link" href="{{ url_for('ck_cart') }}"
           title="Cloud Kitchen cart">🍱
          {% if cart_count %}<span class="cart-badge">{{ cart_count }}</span>{% endif %}
        </a>
        <a class="btn btn-ghost btn-sm" href="{{ url_for('dashboard') }}">Dashboard</a>
        <a class="btn btn-outline btn-sm" href="{{ url_for('logout') }}">Logout</a>
      {% else %}
        <a class="btn btn-ghost btn-sm" href="{{ url_for('signin') }}">User Login</a>
        <a class="btn btn-ghost btn-sm" href="{{ url_for('admin_login') }}">Admin Login</a>
        <a class="btn btn-primary btn-sm" href="{{ url_for('signup') }}">Sign Up</a>
      {% endif %}
    </div>
  </div>
</nav>

{% with messages = get_flashed_messages(with_categories=true) %}
  {% if messages %}
    <div class="flashes">
      {% for cat, msg in messages %}
        <div class="flash flash-{{ cat }}">{{ msg }}</div>
      {% endfor %}
    </div>
  {% endif %}
{% endwith %}

<main>{% block content %}{% endblock %}</main>

<footer id="contact">
  <div class="footer-grid">
    <div>
      <h4>🌿 FitFood</h4>
      <p>Personalized healthy food, exercise recommendations, and a cloud
      kitchen for diet meals — all in one place.</p>
    </div>
    <div>
      <h4>Explore</h4>
      <a href="{{ url_for('home') }}#features">Features</a>
      <a href="{{ url_for('home') }}#chatbot-info">Food Assistant</a>
      <a href="{{ url_for('home') }}#exercise-info">Exercise Assistant</a>
      <a href="{{ url_for('cloud_kitchen') }}">Cloud Kitchen</a>
    </div>
    <div>
      <h4>Support</h4>
      <a href="#">Help Center</a>
      <a href="#">Privacy Policy</a>
      <a href="#">Terms of Service</a>
    </div>
    <div>
      <h4>Contact</h4>
      <a href="#">support@wellness.kitchen</a>
      <p>We're here to help you eat well, move well, and live well.</p>
    </div>
  </div>
  <p class="footer-bottom">
    © 2025 FitFood &nbsp;·&nbsp;
    Recommendations and cloud-kitchen menu are for general wellness purposes
    and are not a substitute for professional medical, nutritional, or
    fitness advice.
  </p>
</footer>

{% block scripts %}{% endblock %}
</body></html>
"""

HOME_HTML = """
{% extends "base.html" %}
{% block content %}

<section class="hero" id="home">
  <div class="container hero-grid">
    <div>
      <h1>Eat Better. <span class="accent-orange">Move Better.</span> <span class="accent">Live Better.</span></h1>
      <p class="lead">FitFood gives you personalized healthy food
      <em>and</em> exercise recommendations, plus a cloud kitchen to order
      ready-to-eat diet meals — all built around your goals and preferences.</p>
      <div class="hero-actions">
        {% if session.get('user_id') %}
          <a class="btn btn-primary btn-lg" href="{{ url_for('dashboard') }}">Go to Dashboard</a>
          <a class="btn btn-pink btn-lg" href="{{ url_for('cloud_kitchen') }}">🍱 Order Diet Food</a>
        {% else %}
          <a class="btn btn-primary btn-lg" href="{{ url_for('signup') }}">Get Started</a>
          <a class="btn btn-pink btn-lg" href="{{ url_for('cloud_kitchen') }}">Explore Cloud Kitchen</a>
        {% endif %}
      </div>
    </div>
    <div class="hero-art"><img src="https://images.unsplash.com/photo-1546069901-ba9599a7e63c?auto=format&fit=crop&fm=jpg&q=90&w=1400" alt="Fresh balanced healthy meal" loading="eager"></div>
  </div>
</section>

<section class="container" id="features" style="padding:60px 0;">
  <div class="center" style="margin-bottom:36px;">
    <h2>Everything you need to eat smart and train smart</h2>
    <p class="muted">Purpose-built features for people who take their fitness
    and food seriously.</p>
  </div>
  <div class="card-grid">
    <div class="card">
      <div class="feature-icon">🎯</div>
      <h3>Personalized Recommendations</h3>
      <p class="muted">Food <em>and</em> exercise suggestions tuned to your age,
      weight, goal, fitness level and available time.</p>
    </div>
    <div class="card">
      <div class="feature-icon">🤖</div>
      <h3>AI Food Assistant</h3>
      <p class="muted">Chat with the Food Assistant to plan meals, swap foods
      and answer nutrition questions.</p>
    </div>
    <div class="card">
      <div class="feature-icon orange">💪</div>
      <h3>AI Exercise Assistant</h3>
      <p class="muted">Get workout ideas for morning, afternoon, evening or
      night — matched to your equipment and any injuries.</p>
    </div>
    <div class="card">
      <div class="feature-icon pink">🍱</div>
      <h3>Cloud Kitchen</h3>
      <p class="muted">Order chef-prepared diet meals — breakfast, lunch, dinner,
      snacks and salads — delivered to your door.</p>
    </div>
    <div class="card">
      <div class="feature-icon orange">📊</div>
      <h3>Nutrition Tracking</h3>
      <p class="muted">See calories, protein, carbs and fat — plus estimated
      calories burned per workout.</p>
    </div>
    <div class="card">
      <div class="feature-icon">🔄</div>
      <h3>Alternative Suggestions</h3>
      <p class="muted">Tap <strong>Change Food</strong> or
      <strong>Change Exercise</strong> for a fresh, suitable option —
      instantly.</p>
    </div>
  </div>
</section>

<section id="about" style="padding:40px 0 60px;">
  <div class="container">
    <div class="card" style="padding:36px;">
      <h2>About FitFood</h2>
      <p class="muted">FitFood is a wellness platform that makes
      healthy living simple, personal and practical. Instead of giving you
      another generic meal plan or workout sheet, we blend your body profile,
      fitness goal, preferences, allergies, injuries and equipment access into
      one clear answer: <em>what should I eat, how should I move, and what
      should I order, right now?</em></p>
    </div>
  </div>
</section>

<section id="chatbot-info" style="padding:40px 0 60px;">
  <div class="container">
    <div class="card" style="padding:36px;">
      <div style="display:flex;gap:20px;flex-wrap:wrap;align-items:center;">
        <div style="font-size:4rem;">🤖</div>
        <div style="flex:1;min-width:260px;">
          <h2 style="margin-bottom:8px;">Meet the Food Assistant</h2>
          <p class="muted">Ask things like <em>"What should I eat for
          breakfast?"</em>, <em>"Give me a high-protein lunch"</em> or
          <em>"I don't like eggs, suggest something else."</em></p>
          {% if session.get('user_id') %}
            <a class="btn btn-primary" href="{{ url_for('chatbot') }}">Open the Food Assistant</a>
          {% else %}
            <a class="btn btn-primary" href="{{ url_for('signin') }}">Sign in to chat</a>
          {% endif %}
        </div>
      </div>
    </div>
  </div>
</section>

<section id="exercise-info" style="padding:40px 0 60px;">
  <div class="container">
    <div class="card" style="padding:36px;">
      <div style="display:flex;gap:20px;flex-wrap:wrap;align-items:center;">
        <div style="font-size:4rem;">💪</div>
        <div style="flex:1;min-width:260px;">
          <h2 style="margin-bottom:8px;">Meet the Exercise Assistant</h2>
          <p class="muted">Ask things like <em>"Give me a morning workout"</em>
          or <em>"My knee hurts, suggest something gentle."</em></p>
          {% if session.get('user_id') %}
            <a class="btn btn-orange" href="{{ url_for('exercise_assistant') }}">Open the Exercise Assistant</a>
          {% else %}
            <a class="btn btn-orange" href="{{ url_for('signin') }}">Sign in to train</a>
          {% endif %}
        </div>
      </div>
    </div>
  </div>
</section>

<section id="kitchen-info" style="padding:40px 0 60px;">
  <div class="container">
    <div class="card" style="padding:36px;border-left:6px solid #f0c0cb;background:linear-gradient(135deg,#fdeef2,#fff);">
      <div style="display:flex;gap:20px;flex-wrap:wrap;align-items:center;">
        <div style="font-size:4rem;">🍱</div>
        <div style="flex:1;min-width:260px;">
          <h2 style="margin-bottom:8px;">Meet the Cloud Kitchen</h2>
          <p class="muted">Chef-prepared diet meals delivered to your door.
          Order breakfast, lunch, dinner, snacks, salads and beverages from a
          curated menu that aligns with your goals.</p>
          <a class="btn btn-pink" href="{{ url_for('cloud_kitchen') }}">Browse the Menu</a>
        </div>
      </div>
    </div>
  </div>
</section>

<section style="padding:40px 0 80px;">
  <div class="container">
    <div class="disclaimer">
      ⚠️ <strong>Safety note:</strong> Food, exercise and cloud-kitchen
      recommendations are for general wellness purposes and are not a
      substitute for professional medical, nutritional, or fitness advice.
    </div>
  </div>
</section>

{% endblock %}
"""

SIGNUP_HTML = """
{% extends "base.html" %}
{% block title %}Sign Up — FitFood{% endblock %}
{% block content %}
<div class="form-card" style="max-width:720px;">
  <h1 style="margin-bottom:6px;">Create your account</h1>
  <p class="muted">Tell us about yourself so we can personalize your food
  AND exercise recommendations.</p>

  {% if error %}<div class="flash flash-error" style="margin-top:16px;">{{ error }}</div>{% endif %}

  <form method="POST" action="{{ url_for('signup') }}">

    <div class="section-head">👤 Basic Information</div>

    <label for="full_name">Full Name *</label>
    <input id="full_name" name="full_name" required value="{{ values.full_name or '' }}">

    <label for="email">Email *</label>
    <input id="email" name="email" type="email" required value="{{ values.email or '' }}">

    <div class="row-2">
      <div>
        <label for="password">Password *</label>
        <input id="password" name="password" type="password" minlength="8" required>
      </div>
      <div>
        <label for="confirm">Confirm Password *</label>
        <input id="confirm" name="confirm" type="password" minlength="8" required>
      </div>
    </div>

    <div class="row-2">
      <div>
        <label for="age">Age *</label>
        <input id="age" name="age" type="number" min="10" max="100" required value="{{ values.age or '' }}">
      </div>
      <div>
        <label for="gender">Gender *</label>
        <select id="gender" name="gender" required>
          <option value="">Select gender</option>
          {% for g in genders %}
            <option value="{{ g }}" {% if values.gender == g %}selected{% endif %}>{{ g }}</option>
          {% endfor %}
        </select>
      </div>
    </div>

    <div class="row-2">
      <div>
        <label for="height_cm">Height (cm) *</label>
        <input id="height_cm" name="height_cm" type="number" step="0.1" min="100" max="250" required
               value="{{ values.height_cm or '' }}">
      </div>
      <div>
        <label for="weight_kg">Weight (kg) *</label>
        <input id="weight_kg" name="weight_kg" type="number" step="0.1" min="30" max="250" required
               value="{{ values.weight_kg or '' }}">
      </div>
    </div>

    <div class="section-head">🎯 Fitness Goal & Activity</div>

    <label for="fitness_goal">Fitness Goal *</label>
    <select id="fitness_goal" name="fitness_goal" required>
      <option value="">Select goal</option>
      {% for fg in goals %}
        <option value="{{ fg }}" {% if values.fitness_goal == fg %}selected{% endif %}>{{ fg }}</option>
      {% endfor %}
    </select>

    <label for="activity_level">Activity Level *</label>
    <select id="activity_level" name="activity_level" required>
      <option value="">Select activity level</option>
      {% for al in activities %}
        <option value="{{ al }}" {% if values.activity_level == al %}selected{% endif %}>{{ al }}</option>
      {% endfor %}
    </select>

    <label for="fitness_level">Fitness Level *</label>
    <select id="fitness_level" name="fitness_level" required>
      <option value="">Select fitness level</option>
      {% for fl in fitness_levels %}
        <option value="{{ fl }}" {% if values.fitness_level == fl %}selected{% endif %}>{{ fl }}</option>
      {% endfor %}
    </select>

    <div class="row-2">
      <div>
        <label for="available_time_min">Available Workout Time *</label>
        <select id="available_time_min" name="available_time_min" required>
          <option value="">Select minutes</option>
          {% for t in available_times %}
            <option value="{{ t }}" {% if values.available_time_min == t|string %}selected{% endif %}>{{ t }} minutes</option>
          {% endfor %}
        </select>
      </div>
      <div>
        <label for="equipment">Equipment Access *</label>
        <select id="equipment" name="equipment" required>
          <option value="">Select equipment</option>
          {% for eq in equipment_options %}
            <option value="{{ eq }}" {% if values.equipment == eq %}selected{% endif %}>{{ eq }}</option>
          {% endfor %}
        </select>
      </div>
    </div>

    <label for="injuries">Injuries / Pain Areas (optional)</label>
    <input id="injuries" name="injuries" placeholder="e.g. knee, back, shoulder"
           value="{{ values.injuries or '' }}">

    <div class="section-head">🥗 Food Preferences</div>

    <label for="food_preference">Food Preference *</label>
    <select id="food_preference" name="food_preference" required>
      <option value="">Select food preference</option>
      {% for fp in prefs %}
        <option value="{{ fp }}" {% if values.food_preference == fp %}selected{% endif %}>{{ fp }}</option>
      {% endfor %}
    </select>

    <label for="allergies">Allergies / Foods to Avoid (optional)</label>
    <input id="allergies" name="allergies" placeholder="e.g. nuts, dairy, gluten"
           value="{{ values.allergies or '' }}">

    <label for="disliked_foods">Foods You Dislike (optional)</label>
    <input id="disliked_foods" name="disliked_foods" placeholder="e.g. mushroom, brinjal"
           value="{{ values.disliked_foods or '' }}">

    <button class="btn btn-primary btn-lg btn-block" type="submit" style="margin-top:24px;">
      Create Account
    </button>
  </form>

  <p class="center" style="margin-top:20px;">Already have an account?
    <a href="{{ url_for('signin') }}">Sign In</a>
  </p>
</div>

<script>
  document.querySelector('form').addEventListener('submit', function(e){
    const p = document.getElementById('password').value;
    const c = document.getElementById('confirm').value;
    if (p !== c) { e.preventDefault(); alert('Passwords do not match.'); return; }
    if (p.length < 8) { e.preventDefault(); alert('Password must be at least 8 characters.'); return; }
  });
</script>
{% endblock %}
"""

SIGNIN_HTML = """
{% extends "base.html" %}
{% block title %}User Login — FitFood{% endblock %}
{% block content %}
<style>
.auth-wrap{display:grid;grid-template-columns:1fr 1fr;max-width:930px;margin:48px auto 70px;box-shadow:0 12px 50px #162b1a12;border-radius:12px;overflow:hidden;background:#fff}
.auth-art{background:#e7f0e8;padding:42px;display:flex;flex-direction:column;justify-content:center}
.auth-art h2{font-size:40px;line-height:1.1;margin:14px 0;letter-spacing:-1.5px}
.auth-art img{width:100%;height:220px;object-fit:cover;border-radius:9px}
.auth-panel{padding:48px}.auth-panel h1{font-size:29px;margin:12px 0}.auth-panel .form{display:grid;gap:15px;margin-top:24px}
.auth-panel label{font-size:12px;font-weight:700;display:grid;gap:7px}.auth-panel input{width:100%;padding:12px;border:1px solid #dfe6df;border-radius:6px}
.auth-panel .form-foot{font-size:12px;margin-top:18px}.auth-panel a{color:#245b45;font-weight:700}
@media(max-width:700px){.auth-wrap{grid-template-columns:1fr;margin:22px 12px}.auth-art{padding:26px}.auth-art h2{font-size:32px}.auth-art img{height:150px}.auth-panel{padding:28px}}
</style>
<div class="auth-wrap">
  <div class="auth-art"><span class="eyebrow">A HEALTHIER YOU STARTS HERE</span><h2>Good food.<br>Good mood.</h2>
    <img src="https://images.unsplash.com/photo-1512621776951-a57141f2eefd?auto=format&fit=crop&w=900&q=85" alt="Fresh healthy salad">
  </div>
  <div class="auth-panel"><span class="eyebrow">WELCOME BACK</span><h1>Log in to FitFood</h1>
    <p class="muted">Your healthy routine is waiting for you.</p>
    {% if error %}<div class="flash flash-error" style="margin-top:16px;">{{ error }}</div>{% endif %}
    <form method="POST" action="{{ url_for('signin') }}" class="form">
      <label>Email address<input name="email" type="email" required value="{{ email or '' }}" placeholder="you@example.com"></label>
      <label>Password<input name="password" type="password" required placeholder="Enter your password"></label>
      <button class="btn btn-primary btn-block" type="submit">Log in →</button>
    </form>
    <p class="form-foot"><a href="/forgot-password">Forgot password?</a></p>
    <p class="form-foot">New to FitFood? <a href="{{ url_for('signup') }}">Create an account</a></p>
    <p class="form-foot"><a href="{{ url_for('admin_login') }}">Administrator login</a></p>
  </div>
</div>
{% endblock %}
"""

DASHBOARD_HTML = """
{% extends "base.html" %}
{% block title %}Dashboard — FitFood{% endblock %}
{% block content %}
<section class="container" style="padding:40px 0;">
  <div class="dash-header">
    <div>
      <h1 style="margin:0;">Welcome back, {{ user.full_name.split(' ')[0] }} 👋</h1>
      <p class="muted">Here's what we recommend for you today.</p>
      <div class="profile-chips">
        <span class="chip chip-strong">🎯 {{ user.fitness_goal or '—' }}</span>
        <span class="chip">⚖️ {{ user.weight_kg or '—' }} kg</span>
        <span class="chip">📏 {{ user.height_cm or '—' }} cm</span>
        <span class="chip">🏃 {{ user.activity_level or '—' }}</span>
        <span class="chip chip-orange">🥗 {{ user.food_preference or '—' }}</span>
        <span class="chip chip-orange">💪 {{ user.fitness_level or '—' }}</span>
      </div>
    </div>
    <div style="display:flex;gap:10px;flex-wrap:wrap;">
      <a class="btn btn-outline" href="{{ url_for('profile') }}">⚙️ Profile Settings</a>
      <a class="btn btn-primary" href="{{ url_for('chatbot') }}">🤖 Food Assistant</a>
      <a class="btn btn-orange" href="{{ url_for('exercise_assistant') }}">💪 Exercise</a>
      <a class="btn btn-pink" href="{{ url_for('cloud_kitchen') }}">🍱 Cloud Kitchen</a>
    </div>
  </div>

  <div class="disclaimer">
    ⚠️ Recommendations are for general wellness purposes and are not a
    substitute for professional medical, nutritional, or fitness advice.
  </div>

  <div class="card" style="margin-bottom:26px;">
    <h3 style="margin-bottom:8px;">Your Personal Fitness Recommendation</h3>
    <p class="muted">{{ goal_message }}</p>
    <div class="nutri-grid">
      <div class="nutri"><div class="nutri-val">{{ nutrition.target_calories }}</div><div class="nutri-lbl">Daily kcal target</div></div>
      <div class="nutri"><div class="nutri-val">{{ nutrition_today.calories|int }}</div><div class="nutri-lbl">Calories logged</div></div>
      <div class="nutri"><div class="nutri-val">{{ nutrition_today.exercise_calories_burned }}</div><div class="nutri-lbl">Exercise kcal (estimated)</div></div>
      <div class="nutri"><div class="nutri-val">{{ nutrition.bmi }}</div><div class="nutri-lbl">BMI estimate</div></div>
    </div>
    <h4 style="margin:18px 0 10px;">Today's Nutrition Tracking</h4>
    <div class="nutri-grid">
      <div class="nutri"><div class="nutri-val">{{ nutrition_today.protein|int }}g</div><div class="nutri-lbl">Protein consumed / {{ nutrition.protein_target }}g target</div></div>
      <div class="nutri"><div class="nutri-val">{{ nutrition_today.carbs|int }}g</div><div class="nutri-lbl">Carbohydrates</div></div>
      <div class="nutri"><div class="nutri-val">{{ nutrition_today.fat|int }}g</div><div class="nutri-lbl">Fat</div></div>
      <div class="nutri"><div class="nutri-val">{{ nutrition_today.entries }}</div><div class="nutri-lbl">Food diary entries</div></div>
    </div>
    <p class="hint" style="margin-top:12px;">Calories remaining to your estimated daily target: <strong>{{ nutrition_today.calories_remaining }} kcal</strong>. Nutrition totals update when you log a meal from the Food Assistant or Food Library. Exercise calories are estimates based on the recorded exercise duration.</p>
    <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:10px;">
      <a class="btn btn-outline btn-sm" href="{{ url_for('fitfood_diary') }}">Open Food Diary</a>
      <a class="btn btn-outline btn-sm" href="{{ url_for('diet_plans') }}">View My Smart Diet Plan</a>
    </div>
  </div>

  <h2 style="margin:30px 0 8px;">✨ Recommendations based on your profile</h2>
  <p class="muted">These meal ideas use your goal, food preference, allergies and foods you have asked us to avoid.</p>
  <div class="meal-grid">
    {% for meal_key, food in personalized_foods.items() %}
    <div class="meal-card">
      <div class="meal-emoji">{{ food.icon }}</div>
      <div class="meal-name">{{ food.name }}</div>
      <div class="meal-sub">{{ food.calories }} kcal · {{ food.protein }}g protein</div>
      <div class="meal-sub">{{ meal_key.title() }} · selected for {{ user.fitness_goal or 'General Fitness' }}</div>
      <a class="btn btn-outline btn-sm" style="margin-top:12px;" href="{{ url_for('chatbot', meal=meal_key) }}">Ask Food Assistant</a>
    </div>
    {% endfor %}
  </div>
  {% if personalized_exercise %}
  <div class="card" style="margin:18px 0 28px;">
    <h3>💪 Your suggested exercise</h3>
    <p><strong>{{ personalized_exercise.icon }} {{ personalized_exercise.name }}</strong></p>
    <p class="muted">{{ personalized_exercise.duration_min }} minutes · {{ personalized_exercise.intensity }} intensity · about {{ (personalized_exercise.duration_min * personalized_exercise.calories_per_min)|int }} kcal estimated</p>
    <a class="btn btn-outline-orange btn-sm" href="{{ url_for('exercise_assistant', session='morning') }}">Open Exercise Assistant</a>
  </div>
  {% endif %}

  <h2 style="margin-bottom:6px;">🍽️ Plan your meals</h2>
  <p class="muted" style="margin-bottom:18px;">Pick a meal and let the Food Assistant recommend something suited to you.</p>

  <div class="meal-grid">
    {% for meal, data in meals.items() %}
    <a href="{{ url_for('chatbot', meal=meal) }}" class="meal-card">
      <div class="meal-emoji">{{ data.emoji }}</div>
      <div class="meal-name">{{ data.label }}</div>
      <div class="meal-sub">{{ data.foods_count }} suitable options</div>
      <div style="margin-top:14px;">
        <span class="btn btn-outline btn-sm">Open Assistant</span>
      </div>
    </a>
    {% endfor %}
  </div>

  <h2 style="margin:36px 0 6px;">💪 Plan your workouts</h2>
  <p class="muted" style="margin-bottom:18px;">Pick a session and let the Exercise Assistant recommend a workout that fits.</p>

  <div class="meal-grid">
    {% for s, data in exercises.items() %}
    <a href="{{ url_for('exercise_assistant', session=s) }}" class="meal-card exercise">
      <div class="meal-emoji">{{ data.emoji }}</div>
      <div class="meal-name">{{ data.label }}</div>
      <div class="meal-sub">{{ data.exercises_count }} suitable exercises</div>
      <div style="margin-top:14px;">
        <span class="btn btn-outline-orange btn-sm">Open Assistant</span>
      </div>
    </a>
    {% endfor %}
  </div>

  <h2 style="margin:36px 0 6px;">🍱 Order from the Cloud Kitchen</h2>
  <p class="muted" style="margin-bottom:18px;">Chef-prepared diet meals delivered to your door.</p>

  <div class="meal-grid">
    <a href="{{ url_for('cloud_kitchen') }}" class="meal-card kitchen">
      <div class="meal-emoji">🍱</div>
      <div class="meal-name">Browse full menu</div>
      <div class="meal-sub">{{ menu_count }} dishes available</div>
      <div style="margin-top:14px;">
        <span class="btn btn-outline-pink btn-sm">Open Kitchen</span>
      </div>
    </a>
    <a href="{{ url_for('ck_orders') }}" class="meal-card kitchen">
      <div class="meal-emoji">📦</div>
      <div class="meal-name">My orders</div>
      <div class="meal-sub">{{ order_count }} past orders</div>
      <div style="margin-top:14px;">
        <span class="btn btn-outline-pink btn-sm">View Orders</span>
      </div>
    </a>
    <a href="{{ url_for('ck_cart') }}" class="meal-card kitchen">
      <div class="meal-emoji">🛒</div>
      <div class="meal-name">My cart</div>
      <div class="meal-sub">{{ cart_count }} items</div>
      <div style="margin-top:14px;">
        <span class="btn btn-outline-pink btn-sm">View Cart</span>
      </div>
    </a>
  </div>

  <h2 style="margin:36px 0 14px;">🍽️ Recently recommended foods</h2>
  {% if history %}
    <div class="card" style="padding:0;overflow:hidden;">
      <table style="width:100%;border-collapse:collapse;">
        <thead>
          <tr style="background:#f6fbf7;text-align:left;font-size:.9rem;">
            <th style="padding:14px 18px;">Food</th>
            <th style="padding:14px 18px;">Meal</th>
            <th style="padding:14px 18px;">When</th>
          </tr>
        </thead>
        <tbody>
          {% for h in history %}
          <tr style="border-top:1px solid var(--border);">
            <td style="padding:14px 18px;font-weight:600;">{{ h.icon }} {{ h.name }}</td>
            <td style="padding:14px 18px;color:var(--muted);">{{ h.meal_label }}</td>
            <td style="padding:14px 18px;color:var(--muted);">{{ h.when }}</td>
          </tr>
          {% endfor %}
        </tbody>
      </table>
    </div>
  {% else %}
    <p class="muted">No recommendations yet. Open the Food Assistant to begin.</p>
  {% endif %}

  <h2 style="margin:36px 0 14px;">💪 Recently recommended exercises</h2>
  {% if exercise_history %}
    <div class="card" style="padding:0;overflow:hidden;">
      <table style="width:100%;border-collapse:collapse;">
        <thead>
          <tr style="background:#fdf6e8;text-align:left;font-size:.9rem;">
            <th style="padding:14px 18px;">Exercise</th>
            <th style="padding:14px 18px;">Session</th>
            <th style="padding:14px 18px;">When</th>
          </tr>
        </thead>
        <tbody>
          {% for h in exercise_history %}
          <tr style="border-top:1px solid var(--border);">
            <td style="padding:14px 18px;font-weight:600;">{{ h.icon }} {{ h.name }}</td>
            <td style="padding:14px 18px;color:var(--muted);">{{ h.session_label }}</td>
            <td style="padding:14px 18px;color:var(--muted);">{{ h.when }}</td>
          </tr>
          {% endfor %}
        </tbody>
      </table>
    </div>
  {% else %}
    <p class="muted">No exercise recommendations yet.</p>
  {% endif %}
</section>
{% endblock %}
"""

CHATBOT_HTML = """
{% extends "base.html" %}
{% block title %}Food Assistant — FitFood{% endblock %}
{% block content %}
<section class="container" style="padding:40px 0;max-width:900px;">
  <div style="display:flex;justify-content:space-between;align-items:center;
       gap:14px;flex-wrap:wrap;margin-bottom:20px;">
    <div>
      <h1 style="margin:0;">🤖 FitFood Food Assistant</h1>
      <p class="muted">Ask about any meal — I'll suggest foods that fit your
      goal, preferences and allergies.</p>
    </div>
    <a class="btn btn-outline btn-sm" href="{{ url_for('dashboard') }}">← Dashboard</a>
  </div>

  <div class="disclaimer">
    ⚠️ Recommendations are for general wellness only and are not a substitute
    for professional medical or nutritional advice.
  </div>

  <div class="chat-shell">
    <div class="chat-header">
      <div>
        <div class="chat-title">🍽️ Conversation</div>
        <div class="hint">Meal focus: <strong id="current-meal">{{ meal_label }}</strong></div>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        {% for m, lbl in meal_buttons %}
          <button class="quick-chip" onclick="setMeal('{{ m }}')">{{ lbl }}</button>
        {% endfor %}
      </div>
    </div>

    <div class="chat-area" id="chat-area">
      <div class="msg bot">
        <div class="avatar">🤖</div>
        <div class="bubble">Hi {{ user.full_name.split(' ')[0] }}! I'm your Food
        Assistant. Ask me <em>"What should I eat for breakfast?"</em> or
        <em>"Give me a high-protein lunch."</em></div>
      </div>
    </div>

    <div class="quick-chips">
      <button class="quick-chip" onclick="quickSend('What should I eat for breakfast?')">Breakfast idea</button>
      <button class="quick-chip" onclick="quickSend('Give me a high-protein lunch.')">High-protein lunch</button>
      <button class="quick-chip" onclick="quickSend('What can I eat after my workout?')">Post-workout snack</button>
      <button class="quick-chip" onclick="quickSend('Give me another option.')">🔄 Change food</button>
    </div>

    <form class="chat-input" onsubmit="return false;">
      <input type="text" id="chat-input" placeholder="Type your message…"
             autocomplete="off" maxlength="400">
      <button class="btn btn-primary" id="send-btn" onclick="sendMessage()">Send</button>
    </form>
  </div>
</section>

<script>
const chatArea = document.getElementById('chat-area');
const inputEl  = document.getElementById('chat-input');
const sendBtn  = document.getElementById('send-btn');
const mealLbl  = document.getElementById('current-meal');
let busy = false;

function escapeHtml(s){
  return String(s).replace(/[&<>"']/g, c => ({
    '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'
  }[c]));
}
function appendMessage(role, html){
  const div = document.createElement('div');
  div.className = 'msg ' + (role === 'user' ? 'user' : 'bot');
  const avatarHtml = role === 'user' ? '<div class="avatar">🧑</div>' : '';
  const avatarLeft = role === 'bot' ? '<div class="avatar">🤖</div>' : '';
  div.innerHTML = avatarLeft + '<div class="bubble">' + html + '</div>' + avatarHtml;
  chatArea.appendChild(div);
  chatArea.scrollTop = chatArea.scrollHeight;
}
function renderFoodCard(food){
  return `
    ${food.image_url ? '<img src="' + escapeHtml(food.image_url) + '" alt="' + escapeHtml(food.name) + '" style="width:100%;max-height:210px;object-fit:cover;border-radius:14px;margin-bottom:12px;">' : ''}
    <div style="font-weight:800;font-size:1.15rem;margin-bottom:4px;">
      ${escapeHtml(food.icon)} ${escapeHtml(food.name)}
    </div>
    <div class="hint" style="margin-bottom:8px;">
      ${escapeHtml(food.category)} — ${escapeHtml(food.meal)}
    </div>
    <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:10px 0;">
      <div class="nutri" style="padding:8px;">
        <div class="nutri-val" style="font-size:1rem;">${food.calories}</div>
        <div class="nutri-lbl">kcal</div>
      </div>
      <div class="nutri" style="padding:8px;">
        <div class="nutri-val" style="font-size:1rem;">${food.protein}g</div>
        <div class="nutri-lbl">Protein</div>
      </div>
      <div class="nutri" style="padding:8px;">
        <div class="nutri-val" style="font-size:1rem;">${food.carbs}g</div>
        <div class="nutri-lbl">Carbs</div>
      </div>
      <div class="nutri" style="padding:8px;">
        <div class="nutri-val" style="font-size:1rem;">${food.fat}g</div>
        <div class="nutri-lbl">Fat</div>
      </div>
    </div>
    <p style="margin:6px 0;"><strong>Ingredients:</strong> ${escapeHtml(food.ingredients)}</p>
    <p style="margin:6px 0;"><strong>Why suitable:</strong> ${escapeHtml(food.why)}</p>
    <p style="margin:6px 0;"><strong>Preparation:</strong> ${escapeHtml(food.prep)}</p>
    <div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap;">
      <button class="btn btn-outline btn-sm" onclick="changeFood()">🔄 Change Food</button>
      <button class="btn btn-primary btn-sm" onclick="logFoodToDiary(${food.id}, this)">＋ Log this meal</button>
    </div>
  `;
}
function setMeal(meal){
  fetch('{{ url_for("api_set_meal") }}', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({meal: meal})
  }).then(()=>{ location.reload(); });
}
function logFoodToDiary(foodId, btn){
  if (btn) btn.disabled = true;
  fetch('{{ url_for("api_food_diary_log") }}', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({food_id: foodId})
  }).then(r => r.json()).then(data => {
    if (btn) { btn.disabled = false; btn.textContent = data.ok ? '✓ Added to Diary' : 'Try again'; }
    appendMessage('bot', escapeHtml(data.message || data.error || 'Could not log this meal.'));
  }).catch(() => {
    if (btn) btn.disabled = false;
    appendMessage('bot', 'Could not save this meal. Please try again.');
  });
}
function changeFood(){
  if (busy) return;
  busy = true; sendBtn.disabled = true;
  fetch('{{ url_for("api_change_food") }}', {method:'POST'})
    .then(r => r.json())
    .then(data => {
      busy = false; sendBtn.disabled = false;
      if (data.ok){ appendMessage('bot', renderFoodCard(data.food)); }
      else { appendMessage('bot', escapeHtml(data.error || 'No other option available.')); }
    }).catch(()=>{ busy=false; sendBtn.disabled=false; });
}
function quickSend(text){ inputEl.value = text; sendMessage(); }
function sendMessage(){
  if (busy) return;
  const text = inputEl.value.trim();
  if (!text) return;
  appendMessage('user', escapeHtml(text));
  inputEl.value = '';
  busy = true; sendBtn.disabled = true;
  fetch('{{ url_for("api_chat") }}', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({message: text})
  }).then(r => r.json())
    .then(data => {
      busy = false; sendBtn.disabled = false;
      let html = '';
      if (data.reply) html += '<p>' + escapeHtml(data.reply) + '</p>';
      if (data.food) html += renderFoodCard(data.food);
      if (!html) html = '<p>Sorry, I did not understand.</p>';
      appendMessage('bot', html);
      if (data.meal_label) mealLbl.textContent = data.meal_label;
    }).catch(()=>{
      busy = false; sendBtn.disabled = false;
      appendMessage('bot', 'Network error. Please try again.');
    });
}
inputEl.addEventListener('keydown', e => {
  if (e.key === 'Enter') { e.preventDefault(); sendMessage(); }
});
</script>
{% endblock %}
"""

EXERCISE_HTML = """
{% extends "base.html" %}
{% block title %}Exercise Assistant — FitFood{% endblock %}
{% block content %}
<section class="container" style="padding:40px 0;max-width:900px;">
  <div style="display:flex;justify-content:space-between;align-items:center;
       gap:14px;flex-wrap:wrap;margin-bottom:20px;">
    <div>
      <h1 style="margin:0;">💪 FitFood Exercise Assistant</h1>
      <p class="muted">Ask about any session — I'll suggest exercises that fit
      your goal, fitness level, equipment and available time.</p>
    </div>
    <a class="btn btn-outline btn-sm" href="{{ url_for('dashboard') }}">← Dashboard</a>
  </div>

  <div class="disclaimer">
    ⚠️ Exercise recommendations are for general wellness only. Stop
    immediately if you feel pain, dizziness, or shortness of breath.
  </div>

  <div class="chat-shell exercise">
    <div class="chat-header">
      <div>
        <div class="chat-title">💪 Conversation</div>
        <div class="hint">Session focus: <strong id="current-session">{{ session_label }}</strong></div>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        {% for s, lbl in session_buttons %}
          <button class="quick-chip" onclick="setSession('{{ s }}')">{{ lbl }}</button>
        {% endfor %}
      </div>
    </div>

    <div class="chat-area" id="chat-area">
      <div class="msg bot">
        <div class="avatar">💪</div>
        <div class="bubble">Hi {{ user.full_name.split(' ')[0] }}! I'm your
        Exercise Assistant.</div>
      </div>
    </div>

    <div class="quick-chips">
      <button class="quick-chip" onclick="quickSend('Give me a morning workout.')">Morning workout</button>
      <button class="quick-chip" onclick="quickSend('Give me an afternoon strength workout.')">Afternoon strength</button>
      <button class="quick-chip" onclick="quickSend('Give me an evening cardio session.')">Evening cardio</button>
      <button class="quick-chip" onclick="quickSend('Give me a relaxing night routine.')">Night wind-down</button>
      <button class="quick-chip" onclick="quickSend('Give me another exercise.')">🔄 Change exercise</button>
    </div>

    <form class="chat-input" onsubmit="return false;">
      <input type="text" id="chat-input" placeholder="Type your message…"
             autocomplete="off" maxlength="400">
      <button class="btn btn-orange" id="send-btn" onclick="sendMessage()">Send</button>
    </form>
  </div>
</section>

<script>
const chatArea = document.getElementById('chat-area');
const inputEl  = document.getElementById('chat-input');
const sendBtn  = document.getElementById('send-btn');
const sessLbl  = document.getElementById('current-session');
let busy = false;

function escapeHtml(s){
  return String(s).replace(/[&<>"']/g, c => ({
    '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'
  }[c]));
}
function appendMessage(role, html){
  const div = document.createElement('div');
  div.className = 'msg ' + (role === 'user' ? 'user' : 'bot');
  const avatarHtml = role === 'user' ? '<div class="avatar">🧑</div>' : '';
  const avatarLeft = role === 'bot' ? '<div class="avatar">💪</div>' : '';
  div.innerHTML = avatarLeft + '<div class="bubble">' + html + '</div>' + avatarHtml;
  chatArea.appendChild(div);
  chatArea.scrollTop = chatArea.scrollHeight;
}
function renderExerciseCard(ex){
  return `
    <div style="font-weight:800;font-size:1.15rem;margin-bottom:4px;">
      ${escapeHtml(ex.icon)} ${escapeHtml(ex.name)}
    </div>
    <div class="hint" style="margin-bottom:8px;">
      ${escapeHtml(ex.category)} — ${escapeHtml(ex.session)} — ${escapeHtml(ex.intensity)} intensity
    </div>
    <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:10px 0;">
      <div class="nutri orange" style="padding:8px;">
        <div class="nutri-val" style="font-size:1rem;">${ex.duration_min}</div>
        <div class="nutri-lbl">min</div>
      </div>
      <div class="nutri orange" style="padding:8px;">
        <div class="nutri-val" style="font-size:1rem;">${ex.calories_burned}</div>
        <div class="nutri-lbl">kcal</div>
      </div>
      <div class="nutri orange" style="padding:8px;">
        <div class="nutri-val" style="font-size:.95rem;">${escapeHtml(ex.difficulty)}</div>
        <div class="nutri-lbl">level</div>
      </div>
      <div class="nutri orange" style="padding:8px;">
        <div class="nutri-val" style="font-size:.95rem;">${escapeHtml(ex.intensity)}</div>
        <div class="nutri-lbl">intensity</div>
      </div>
    </div>
    <p style="margin:6px 0;"><strong>Targets:</strong> ${escapeHtml(ex.muscles)}</p>
    <p style="margin:6px 0;"><strong>How to do it:</strong> ${escapeHtml(ex.how_to)}</p>
    <p style="margin:6px 0;"><strong>Why suitable:</strong> ${escapeHtml(ex.why)}</p>
    <p style="margin:6px 0;"><strong>Cautions:</strong> ${escapeHtml(ex.cautions)}</p>
    <div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap;">
      <button class="btn btn-outline-orange btn-sm" onclick="changeExercise()">🔄 Change Exercise</button>
      <button class="btn btn-orange btn-sm" onclick="completeExercise(${ex.id}, this)">✓ Mark Completed</button>
    </div>
  `;
}
function setSession(s){
  fetch('{{ url_for("api_exercise_set_session") }}', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({session: s})
  }).then(()=>{ location.reload(); });
}
function completeExercise(exerciseId, btn){
  if (btn) btn.disabled = true;
  fetch('{{ url_for("api_exercise_complete") }}', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({exercise_id: exerciseId})
  }).then(r => r.json()).then(data => {
    if (btn) { btn.disabled = false; btn.textContent = data.ok ? '✓ Logged' : 'Try again'; }
    appendMessage('bot', escapeHtml(data.message || data.error || 'Could not log this workout.'));
  }).catch(() => {
    if (btn) btn.disabled = false;
    appendMessage('bot', 'Could not save this workout. Please try again.');
  });
}
function changeExercise(){
  if (busy) return;
  busy = true; sendBtn.disabled = true;
  fetch('{{ url_for("api_exercise_change") }}', {method:'POST'})
    .then(r => r.json())
    .then(data => {
      busy = false; sendBtn.disabled = false;
      if (data.ok){ appendMessage('bot', renderExerciseCard(data.exercise)); }
      else { appendMessage('bot', escapeHtml(data.error || 'No other option available.')); }
    }).catch(()=>{ busy=false; sendBtn.disabled=false; });
}
function quickSend(text){ inputEl.value = text; sendMessage(); }
function sendMessage(){
  if (busy) return;
  const text = inputEl.value.trim();
  if (!text) return;
  appendMessage('user', escapeHtml(text));
  inputEl.value = '';
  busy = true; sendBtn.disabled = true;
  fetch('{{ url_for("api_exercise_chat") }}', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({message: text})
  }).then(r => r.json())
    .then(data => {
      busy = false; sendBtn.disabled = false;
      let html = '';
      if (data.reply) html += '<p>' + escapeHtml(data.reply) + '</p>';
      if (data.exercise) html += renderExerciseCard(data.exercise);
      if (!html) html = '<p>Sorry, I did not understand.</p>';
      appendMessage('bot', html);
      if (data.session_label) sessLbl.textContent = data.session_label;
    }).catch(()=>{
      busy = false; sendBtn.disabled = false;
      appendMessage('bot', 'Network error. Please try again.');
    });
}
inputEl.addEventListener('keydown', e => {
  if (e.key === 'Enter') { e.preventDefault(); sendMessage(); }
});
</script>
{% endblock %}
"""

CLOUD_KITCHEN_HTML = """
{% extends "base.html" %}
{% block title %}Cloud Kitchen — FitFood{% endblock %}
{% block content %}

<section class="ck-hero">
  <div class="container ck-hero-grid">
    <div>
      <h1>Fresh, chef-prepared <span class="accent">diet meals</span>, delivered.</h1>
      <p class="lead">Order breakfast, lunch, dinner, snacks, salads and
      beverages — all curated to fit your fitness goals and food preferences.</p>
      <div style="display:flex;gap:10px;flex-wrap:wrap;">
        <a class="btn btn-pink btn-lg" href="#menu">Browse the Menu</a>
        <a class="btn btn-outline-pink btn-lg" href="{{ url_for('ck_cart') }}">
          🛒 View Cart
          {% if cart_count %}({{ cart_count }}){% endif %}
        </a>
      </div>
    </div>
    <div class="ck-hero-art"><img src="https://images.unsplash.com/photo-1512621776951-a57141f2eefd?auto=format&fit=crop&fm=jpg&q=85&w=1200" alt="Fresh balanced healthy meal" style="width:100%;height:100%;min-height:230px;object-fit:cover;border-radius:26px"></div>
  </div>
</section>

<section class="container" id="menu" style="padding:20px 0 60px;">

  <div class="ck-filters">
    {% for cat in categories %}
      <a class="ck-cat {% if cat == current_category %}active{% endif %}"
         href="{{ url_for('cloud_kitchen', category=cat, q=search_query) }}">{{ cat }}</a>
    {% endfor %}
    <form class="ck-search" method="GET" action="{{ url_for('cloud_kitchen') }}">
      <input type="hidden" name="category" value="{{ current_category }}">
      <input type="text" name="q" value="{{ search_query }}"
             placeholder="🔍 Search dishes…">
    </form>
  </div>

  {% if not items %}
    <div class="ck-empty">
      <div class="big">🍽️</div>
      <h3 style="margin-bottom:6px;">No dishes found</h3>
      <p>Try a different category or search term.</p>
      <a class="btn btn-primary" href="{{ url_for('cloud_kitchen') }}" style="margin-top:12px;">Reset</a>
    </div>
  {% else %}
    <div class="ck-grid">
      {% for item in items %}
      {% set g = 'g' ~ (loop.index0 % 4 + 1) %}
      <div class="ck-card">
        <div class="ck-thumb {{ g }}">
          <div class="ck-badges">
            {% if item.veg %}
              <span class="ck-badge veg">🟢 Veg</span>
            {% else %}
              <span class="ck-badge nonveg">🔴 Non-Veg</span>
            {% endif %}
            {% if item.vegan %}
              <span class="ck-badge vegan">🌱 Vegan</span>
            {% endif %}
          </div>
          {% if item.image_url %}
            <img src="{{ item.image_url }}" alt="{{ item.name }}"
                 onerror="this.style.display='none';this.nextElementSibling.style.display='flex';">
            <div class="emoji behind">{{ item.icon }}</div>
          {% else %}
            <div class="emoji">{{ item.icon }}</div>
          {% endif %}
        </div>
        <div class="ck-body">
          <div class="ck-name">{{ item.name }}</div>
          <div class="ck-desc">{{ item.description }}</div>
          <div class="ck-meta">
            <span class="ck-pill">{{ item.calories }} kcal</span>
            <span class="ck-pill orange">{{ item.protein }}g protein</span>
            {% for tag in item.tags[:1] %}
              <span class="ck-pill pink">{{ tag }}</span>
            {% endfor %}
          </div>
          <div class="ck-footer">
            <div class="ck-price">₹{{ item.price }}<small> · {{ item.prep_time_min }} min</small><small style="display:block;color:var(--muted);">{{ item.stock_qty }} packages available</small></div>
            {% if item.stock_qty|int <= 0 %}
              <button class="btn btn-outline btn-sm" disabled>Out of Stock</button>
            {% else %}
              <button class="btn btn-pink btn-sm" onclick="addToCart({{ item.id }}, this)">+ Add</button>
            {% endif %}
          </div>
        </div>
      </div>
      {% endfor %}
    </div>
  {% endif %}
</section>

<a id="cart-float" class="ck-cart-float {% if cart_count %}show{% endif %}"
   href="{{ url_for('ck_cart') }}">
  🛒 View Cart <span class="ck-count" id="cart-count">{{ cart_count }}</span>
</a>

<script>
function addToCart(itemId, btn){
  fetch('{{ url_for("api_cart_add") }}', {
    method: 'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify({item_id: itemId, qty: 1})
  })
  .then(r => r.json())
  .then(data => {
    if (data.ok){
      document.getElementById('cart-count').textContent = data.count;
      document.getElementById('cart-float').classList.add('show');
      const old = btn.textContent;
      btn.textContent = '✓ Added';
      btn.classList.remove('btn-pink');
      btn.classList.add('btn-outline-pink');
      setTimeout(()=>{
        btn.textContent = old;
        btn.classList.add('btn-pink');
        btn.classList.remove('btn-outline-pink');
      }, 900);
    }
  });
}
</script>
{% endblock %}
"""

CART_HTML = """
{% extends "base.html" %}
{% block title %}My Cart — FitFood{% endblock %}
{% block content %}
<section class="container" style="padding:40px 0;max-width:960px;">
  <div style="display:flex;justify-content:space-between;align-items:center;
       flex-wrap:wrap;gap:12px;margin-bottom:22px;">
    <div>
      <h1 style="margin:0;">🛒 My Cart</h1>
      <p class="muted">Review your items and proceed to checkout.</p>
    </div>
    <a class="btn btn-outline btn-sm" href="{{ url_for('cloud_kitchen') }}">← Continue shopping</a>
  </div>

  {% if not lines %}
    <div class="ck-empty">
      <div class="big">🛒</div>
      <h3 style="margin-bottom:6px;">Your cart is empty</h3>
      <p>Add some delicious diet meals to get started.</p>
      <a class="btn btn-pink" href="{{ url_for('cloud_kitchen') }}" style="margin-top:12px;">
        Browse the Menu
      </a>
    </div>
  {% else %}
    {% if stock_warnings %}<div class="flash flash-error">{{ stock_warnings|join(' ') }}</div>{% endif %}
    <table class="ck-cart-table">
      <thead>
        <tr>
          <th>Item</th>
          <th>Price</th>
          <th>Qty</th>
          <th>Total</th>
          <th></th>
        </tr>
      </thead>
      <tbody>
        {% for line in lines %}
        <tr id="line-{{ line.item.id }}">
          <td>
            <div style="display:flex;align-items:center;gap:12px;">
              <div style="font-size:2rem;">{{ line.item.icon }}</div>
              <div>
                <div style="font-weight:800;">{{ line.item.name }}</div>
                <div class="hint">{{ line.item.calories }} kcal · {{ line.item.protein }}g protein</div>
              </div>
            </div>
          </td>
          <td>₹{{ line.item.price }}</td>
          <td>
            <div class="ck-qty">
              <button onclick="updateQty({{ line.item.id }}, {{ line.qty - 1 }})">−</button>
              <span>{{ line.qty }}</span>
              <button onclick="updateQty({{ line.item.id }}, {{ line.qty + 1 }})">+</button>
            </div>
          </td>
          <td style="font-weight:800;">₹{{ line.line_total }}</td>
          <td>
            <button class="btn btn-danger btn-sm"
                    onclick="removeItem({{ line.item.id }})"
                    style="border-color:#f0b9b9;color:#b13a3a;background:#fff;">✕</button>
          </td>
        </tr>
        {% endfor %}
      </tbody>
    </table>

    <div class="ck-summary">
      <div class="row"><span>Subtotal</span><span>₹{{ totals.subtotal }}</span></div>
      <div class="row"><span>GST (5%)</span><span>₹{{ totals.tax }}</span></div>
      <div class="row">
        <span>Delivery fee</span>
        <span>
          {% if totals.delivery_fee == 0 %}
            <span style="color:var(--green-dark);font-weight:800;">FREE</span>
          {% else %}
            ₹{{ totals.delivery_fee }}
          {% endif %}
        </span>
      </div>
      {% if totals.delivery_fee > 0 %}
      <div class="hint" style="margin-top:4px;">
        Add ₹{{ free_threshold - totals.subtotal }} more to unlock free delivery.
      </div>
      {% endif %}
      <div class="row total"><span>Total</span><span>₹{{ totals.total }}</span></div>

      <a class="btn btn-pink btn-lg btn-block" href="{{ url_for('ck_checkout') }}"
         style="margin-top:18px;">
        Proceed to Checkout →
      </a>
    </div>
  {% endif %}
</section>

<script>
function updateQty(itemId, newQty){
  if (newQty < 0) return;
  fetch('{{ url_for("api_cart_update") }}', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({item_id: itemId, qty: newQty})
  }).then(r => r.json()).then(data => {
    if (data.ok){ location.reload(); }
  });
}
function removeItem(itemId){
  fetch('{{ url_for("api_cart_remove") }}', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({item_id: itemId})
  }).then(()=>{ location.reload(); });
}
</script>
{% endblock %}
"""

CHECKOUT_HTML = """
{% extends "base.html" %}
{% block title %}Checkout — FitFood{% endblock %}
{% block content %}
<section class="container" style="padding:40px 0;max-width:800px;">
  <div style="display:flex;justify-content:space-between;align-items:center;
       flex-wrap:wrap;gap:12px;margin-bottom:22px;">
    <div>
      <h1 style="margin:0;">🧾 Checkout</h1>
      <p class="muted">Confirm your delivery details.</p>
    </div>
    <a class="btn btn-outline btn-sm" href="{{ url_for('ck_cart') }}">← Back to Cart</a>
  </div>

  <div class="card" style="margin-bottom:22px;">
    <h3 style="margin-bottom:12px;">Order summary</h3>
    <ul class="ck-order-items">
      {% for line in lines %}
        <li style="display:flex;justify-content:space-between;">
          <span>{{ line.item.icon }} {{ line.item.name }} × {{ line.qty }}</span>
          <span style="font-weight:800;">₹{{ line.line_total }}</span>
        </li>
      {% endfor %}
    </ul>
    <div style="display:flex;justify-content:space-between;padding:8px 0;
         border-top:1px dashed var(--border);margin-top:8px;">
      <span>Subtotal</span><span>₹{{ totals.subtotal }}</span>
    </div>
    <div style="display:flex;justify-content:space-between;padding:6px 0;">
      <span>GST (5%)</span><span>₹{{ totals.tax }}</span>
    </div>
    <div style="display:flex;justify-content:space-between;padding:6px 0;">
      <span>Delivery</span>
      <span>
        {% if totals.delivery_fee == 0 %}
          <strong style="color:var(--green-dark);">FREE</strong>
        {% else %}₹{{ totals.delivery_fee }}{% endif %}
      </span>
    </div>
    <div style="display:flex;justify-content:space-between;padding:12px 0 0;
         border-top:2px solid var(--border);margin-top:8px;font-weight:800;
         font-size:1.15rem;">
      <span>Total</span><span style="color:var(--pink-dark);">₹{{ totals.total }}</span>
    </div>
  </div>

  <form method="POST" action="{{ url_for('ck_checkout') }}" class="card"
        id="checkout-form">
    <h3 style="margin-bottom:12px;">Delivery details</h3>

    {% if error %}<div class="flash flash-error" style="margin-bottom:12px;">{{ error }}</div>{% endif %}

    <label for="phone">Phone Number *</label>
    <input id="phone" name="phone" type="tel" required
           value="{{ user.phone or '' }}" placeholder="e.g. 9876543210"
           pattern="[0-9+() -]{7,20}">

    <label for="address">Delivery Address *</label>
    <textarea id="address" name="address" required rows="3"
              placeholder="Flat / House no., Street, Area, City, Pincode"></textarea>

    <label for="delivery_slot">Preferred Delivery Slot *</label>
    <select id="delivery_slot" name="delivery_slot" required>
      <option value="">Select a time slot</option>
      {% for slot in slots %}
        <option value="{{ slot }}">{{ slot }}</option>
      {% endfor %}
    </select>

    <label for="notes">Notes for the kitchen (optional)</label>
    <input id="notes" name="notes" placeholder="e.g. less spicy, no onion">

    <button class="btn btn-pink btn-lg btn-block" type="submit"
            id="place-order-btn" style="margin-top:20px;">
      🍱 Place Order · ₹{{ totals.total }}
    </button>
    <p class="hint center" style="margin-top:12px;">
      Cash on delivery. This is a demo — no real payment is processed.
    </p>
  </form>
</section>

<script>
document.getElementById('checkout-form').addEventListener('submit', function(e){
  var btn = document.getElementById('place-order-btn');
  if (btn.dataset.submitting === '1') { e.preventDefault(); return; }
  btn.dataset.submitting = '1';
  btn.disabled = true;
  btn.textContent = '⏳ Placing your order…';
});
</script>
{% endblock %}
"""

ORDERS_HTML = """
{% extends "base.html" %}
{% block title %}My Orders — FitFood{% endblock %}
{% block content %}
<section class="container" style="padding:40px 0;max-width:900px;">
  <style>
    .order-track{display:flex;gap:5px;margin:16px 0 10px;align-items:flex-start}
    .track-step{flex:1;text-align:center;font-size:.76rem;color:#8b978f;position:relative}
    .track-dot{width:20px;height:20px;border-radius:50%;background:#e5eae5;margin:0 auto 6px;border:2px solid #d6dfd7}
    .track-step.done .track-dot{background:#39875a;border-color:#39875a}
    .track-step.current{color:#236344;font-weight:800}
    .track-step.current .track-dot{background:#fff;border:5px solid #39875a}
    .track-step:after{content:'';height:3px;background:#e5eae5;position:absolute;top:9px;left:calc(50% + 12px);width:calc(100% - 24px)}
    .track-step.done:after{background:#39875a}
    .track-step:last-child:after{display:none}
    .cancelled-note{background:#fff0ef;color:#a8322b;padding:12px;border-radius:10px;margin:14px 0}
  </style>

  <div style="display:flex;justify-content:space-between;align-items:center;
       flex-wrap:wrap;gap:12px;margin-bottom:22px;">
    <div>
      <h1 style="margin:0;">📦 My Orders</h1>
      <p class="muted">Your cloud-kitchen order history.</p>
    </div>
    <a class="btn btn-pink btn-sm" href="{{ url_for('cloud_kitchen') }}">🍱 Order More</a>
  </div>

  {% if error %}<div class="disclaimer" style="border-color:#e6a23c;">{{ error }}</div>{% endif %}
  {% if just_placed %}
    <div class="success-banner">
      <div class="icon">🎉</div>
      <div style="flex:1;min-width:220px;">
        <h2>Your order has been placed successfully!</h2>
        <p>Your order is confirmed. Order ID: <strong>#{{ just_placed }}</strong></p>
      </div>
      <a class="btn btn-pink" href="{{ url_for('ck_order_bill', order_number=just_placed) }}">
        🧾 View Bill
      </a>
    </div>
  {% endif %}

  {% if not orders %}
    <div class="ck-empty">
      <div class="big">📦</div>
      <h3 style="margin-bottom:6px;">No orders yet</h3>
      <p>Your first diet meal is just a click away.</p>
      <a class="btn btn-pink" href="{{ url_for('cloud_kitchen') }}" style="margin-top:12px;">
        Browse the Menu
      </a>
    </div>
  {% else %}
    {% for o in orders %}
    <div class="ck-order-card">
      <div class="ck-order-head">
        <div>
          <div class="ck-order-number">Order #{{ o.order_number }}</div>
          <div class="hint">{{ o.created_at }}</div>
        </div>
        <span class="chip chip-pink">{{ o.status }}</span>
      </div>
      {% if o.status == 'Cancelled' %}
        <div class="cancelled-note">This order was cancelled by the kitchen administrator. Please contact support if you need help.</div>
      {% else %}
        {% set track_steps = ['Confirmed', 'Preparing', 'Out for Delivery', 'Delivered'] %}
        {% set current_step = track_steps.index(o.status) if o.status in track_steps else 0 %}
        <div class="order-track" aria-label="Order progress">
          {% for step in track_steps %}
            <div class="track-step {% if loop.index0 < current_step %}done{% elif loop.index0 == current_step %}current{% endif %}">
              <div class="track-dot"></div>{{ step }}
            </div>
          {% endfor %}
        </div>
        <p class="hint">Current update: <strong>{{ o.status }}</strong></p>
      {% endif %}
      <ul class="ck-order-items">
        {% for line in o['items'] %}
          <li style="display:flex;justify-content:space-between;">
            <span><strong>{{ line.name }}</strong><br><small class="hint">Qty: {{ line.qty }} × ₹{{ line.price }}</small></span>
            <span>₹{{ line.line_total }}</span>
          </li>
        {% endfor %}
      </ul>
      <div style="display:flex;justify-content:space-between;align-items:center;
           flex-wrap:wrap;gap:12px;margin-top:12px;padding-top:12px;
           border-top:1px dashed var(--border);">
        <div class="hint">
          📍 {{ o.address }}<br>
          📞 {{ o.phone }} &nbsp;·&nbsp; 🕐 {{ o.delivery_slot }}
        </div>
        <div style="text-align:right;">
          <div style="font-weight:800;font-size:1.15rem;color:var(--pink-dark);">
            ₹{{ o.total }}
          </div>
          <a class="btn btn-outline-pink btn-sm" style="margin-top:8px;"
             href="{{ url_for('ck_order_bill', order_number=o.order_number) }}">
            🧾 View Bill
          </a>
        </div>
      </div>
    </div>
    {% endfor %}
  {% endif %}
</section>
{% endblock %}
"""

ORDER_BILL_HTML = """
{% extends "base.html" %}
{% block title %}Bill #{{ order.order_number }} — FitFood{% endblock %}
{% block content %}
<div class="bill-wrap">
  <div class="bill">
    <div class="bill-header">
      <div class="bill-brand">
        <div class="mark">🌿</div>
        <div>
          <h2>FitFood</h2>
          <small>Cloud Kitchen · Fresh Diet Meals</small>
        </div>
      </div>
      <div class="bill-meta">
        <div class="title">FITFOOD · ORDER BILL</div>
        <div class="num">#{{ order.order_number }}</div>
        <div class="date">{{ order.created_at }}</div>
      </div>
    </div>

    <div class="bill-cols">
      <div class="bill-col">
        <h4>Billed To (Customer)</h4>
        <p><strong>{{ user.full_name }}</strong></p>
        <p>{{ user.email }}</p>
        <p>📞 {{ order.phone }}</p>
      </div>
      <div class="bill-col">
        <h4>Deliver To</h4>
        <p>{{ order.address }}</p>
        <p><strong>Delivery Slot:</strong> {{ order.delivery_slot }}</p>
        {% if order.notes %}
          <p><strong>Notes:</strong> {{ order.notes }}</p>
        {% endif %}
      </div>
    </div>

    <table class="bill-table">
      <thead>
        <tr>
          <th style="width:50px;">#</th>
          <th>Item</th>
          <th class="center" style="width:70px;">Qty</th>
          <th class="num" style="width:100px;">Rate</th>
          <th class="num" style="width:110px;">Amount</th>
        </tr>
      </thead>
      <tbody>
        {% for line in order['items'] %}
        <tr>
          <td>{{ loop.index }}</td>
          <td><strong>{{ line.name }}</strong></td>
          <td class="center">{{ line.qty }}</td>
          <td class="num">₹{{ line.price }}</td>
          <td class="num">₹{{ line.line_total }}</td>
        </tr>
        {% endfor %}
      </tbody>
    </table>

    <div class="bill-totals">
      <div class="row"><span>Subtotal</span><span>₹{{ order.subtotal }}</span></div>
      <div class="row"><span>GST (5%)</span><span>₹{{ order.tax }}</span></div>
      <div class="row">
        <span>Delivery Fee</span>
        <span>
          {% if order.delivery_fee == 0 %}
            <strong style="color:var(--green-dark);">FREE</strong>
          {% else %}
            ₹{{ order.delivery_fee }}
          {% endif %}
        </span>
      </div>
      <div class="row grand"><span>Grand Total</span><span>₹{{ order.total }}</span></div>
    </div>

    <div class="bill-note">
      <strong>Order Status:</strong> {{ order.status }}<br>
      <strong>Payment Method:</strong> Cash on Delivery<br>
      This is a demo invoice generated by FitFood for informational
      purposes only. No real payment has been processed.
    </div>

    <div class="bill-thanks">
      🌿 Thank you for choosing FitFood!<br>
      <span style="font-weight:500;color:var(--muted);font-size:.95rem;">
        Eat well. Move well. Live well.
      </span>
    </div>
  </div>

  <div class="bill-actions">
    <button class="btn btn-pink btn-lg" onclick="window.print()">
      🖨️ Print / Save as PDF
    </button>
    <a class="btn btn-outline btn-lg" href="{{ url_for('ck_orders') }}">
      📦 Back to Orders
    </a>
    <a class="btn btn-outline btn-lg" href="{{ url_for('cloud_kitchen') }}">
      🍱 Order Again
    </a>
  </div>
</div>
{% endblock %}
"""

# --- NEW: Simple, always-works "Thank you" page after ordering ---
THANK_YOU_HTML = """
{% extends "base.html" %}
{% block title %}Order Confirmed — FitFood{% endblock %}
{% block content %}
<div class="bill-wrap">
  <div style="background:#fff;border:1px solid var(--border);
       border-radius:var(--radius);padding:50px 40px;text-align:center;
       box-shadow:var(--shadow-lg);position:relative;overflow:hidden;">
    <div style="position:absolute;top:0;left:0;right:0;height:8px;
         background:linear-gradient(90deg,#d97a91,#e6a23c,#4a9d6b);
         border-radius:20px 20px 0 0;"></div>

    <div style="font-size:5rem;line-height:1;margin-bottom:10px;">🎉</div>

    <h1 style="color:var(--green-dark);margin:0 0 8px;font-size:2rem;">
      Your order is confirmed!
    </h1>
    <p class="muted" style="font-size:1.1rem;margin-bottom:22px;">
      Your order has been placed successfully and saved to your order history.
    </p>

    <div style="background:var(--green-bg);border-radius:16px;
         padding:20px 24px;margin:0 auto 26px;max-width:420px;
         display:inline-block;text-align:left;">
      <p style="margin:4px 0;"><strong>Order ID:</strong>
        <span style="font-family:'Courier New',monospace;font-weight:800;">
          {{ order_number }}</span></p>
      <p style="margin:4px 0;"><strong>Total Paid:</strong>
        <span style="font-weight:800;color:var(--pink-dark);">₹{{ total }}</span></p>
      <p style="margin:4px 0;"><strong>Delivery Slot:</strong> {{ delivery_slot }}</p>
      <p style="margin:4px 0;"><strong>Delivering to:</strong> {{ address }}</p>
    </div>

    <p style="font-size:1.05rem;color:var(--text-soft);margin-bottom:6px;">
      Our kitchen is preparing your meal now. 🍳
    </p>
    <p class="hint" style="margin-bottom:28px;">
      You'll receive your order during the selected slot.
    </p>

    <div style="display:flex;gap:12px;justify-content:center;flex-wrap:wrap;">
      <a class="btn btn-pink btn-lg"
         href="{{ url_for('ck_order_bill', order_number=order_number) }}">
        🧾 View Bill
      </a>
      <a class="btn btn-primary btn-lg" href="{{ url_for('cloud_kitchen') }}">
        🍱 Order More
      </a>
      <a class="btn btn-outline btn-lg" href="{{ url_for('ck_orders') }}">
        📦 My Orders
      </a>
    </div>

    <p style="margin-top:26px;padding-top:20px;
         border-top:1px dashed var(--border);font-weight:700;
         color:var(--green-dark);">
      🌿 Eat well. Move well. Live well.
    </p>
  </div>
</div>
{% endblock %}
"""

PROFILE_HTML = """
{% extends "base.html" %}
{% block title %}Profile — FitFood{% endblock %}
{% block content %}
<div class="form-card" style="max-width:720px;">
  <h1 style="margin-bottom:6px;">Profile Settings</h1>
  <p class="muted">Keep your details up to date — both assistants use them
  to personalize recommendations.</p>

  {% if saved %}<div class="flash flash-success" style="margin-top:16px;">✓ Profile updated successfully.</div>{% endif %}
  {% if error %}<div class="flash flash-error" style="margin-top:16px;">{{ error }}</div>{% endif %}

  <form method="POST" action="{{ url_for('profile') }}">

    <div class="section-head">👤 Basic Information</div>

    <label for="full_name">Full Name</label>
    <input id="full_name" name="full_name" required value="{{ user.full_name or '' }}">

    <label for="email">Email</label>
    <input id="email" name="email" type="email" required value="{{ user.email or '' }}">

    <div class="row-2">
      <div>
        <label for="age">Age</label>
        <input id="age" name="age" type="number" min="10" max="100" value="{{ user.age or '' }}">
      </div>
      <div>
        <label for="gender">Gender</label>
        <select id="gender" name="gender">
          {% for g in genders %}
            <option value="{{ g }}" {% if user.gender == g %}selected{% endif %}>{{ g }}</option>
          {% endfor %}
        </select>
      </div>
    </div>

    <div class="row-2">
      <div>
        <label for="height_cm">Height (cm)</label>
        <input id="height_cm" name="height_cm" type="number" step="0.1" value="{{ user.height_cm or '' }}">
      </div>
      <div>
        <label for="weight_kg">Weight (kg)</label>
        <input id="weight_kg" name="weight_kg" type="number" step="0.1" value="{{ user.weight_kg or '' }}">
      </div>
    </div>

    <div class="section-head">🎯 Fitness Goals & Exercise Preferences</div>

    <label for="fitness_goal">Fitness Goal</label>
    <select id="fitness_goal" name="fitness_goal">
      {% for fg in goals %}
        <option value="{{ fg }}" {% if user.fitness_goal == fg %}selected{% endif %}>{{ fg }}</option>
      {% endfor %}
    </select>

    <label for="activity_level">Activity Level</label>
    <select id="activity_level" name="activity_level">
      {% for al in activities %}
        <option value="{{ al }}" {% if user.activity_level == al %}selected{% endif %}>{{ al }}</option>
      {% endfor %}
    </select>

    <label for="fitness_level">Fitness Level</label>
    <select id="fitness_level" name="fitness_level">
      {% for fl in fitness_levels %}
        <option value="{{ fl }}" {% if user.fitness_level == fl %}selected{% endif %}>{{ fl }}</option>
      {% endfor %}
    </select>

    <div class="row-2">
      <div>
        <label for="available_time_min">Available Workout Time (minutes)</label>
        <select id="available_time_min" name="available_time_min">
          {% for t in available_times %}
            <option value="{{ t }}" {% if user.available_time_min == t %}selected{% endif %}>{{ t }} minutes</option>
          {% endfor %}
        </select>
      </div>
      <div>
        <label for="equipment">Equipment Access</label>
        <select id="equipment" name="equipment">
          {% for eq in equipment_options %}
            <option value="{{ eq }}" {% if user.equipment == eq %}selected{% endif %}>{{ eq }}</option>
          {% endfor %}
        </select>
      </div>
    </div>

    <label for="injuries">Injuries / Pain Areas (comma-separated)</label>
    <input id="injuries" name="injuries" value="{{ user.injuries or '' }}"
           placeholder="e.g. knee, back, shoulder">

    <div class="section-head">🥗 Food Preferences</div>

    <label for="food_preference">Food Preference</label>
    <select id="food_preference" name="food_preference">
      {% for fp in prefs %}
        <option value="{{ fp }}" {% if user.food_preference == fp %}selected{% endif %}>{{ fp }}</option>
      {% endfor %}
    </select>

    <label for="allergies">Allergies (comma-separated)</label>
    <input id="allergies" name="allergies" value="{{ user.allergies or '' }}"
           placeholder="e.g. nuts, dairy, gluten">

    <label for="disliked_foods">Disliked Foods (comma-separated)</label>
    <input id="disliked_foods" name="disliked_foods" value="{{ user.disliked_foods or '' }}"
           placeholder="e.g. mushroom, brinjal">

    <button class="btn btn-primary btn-lg btn-block" type="submit" style="margin-top:24px;">
      💾 Save Changes
    </button>
  </form>

  <p class="center" style="margin-top:20px;">
    <a href="{{ url_for('dashboard') }}">← Back to Dashboard</a>
  </p>
</div>
{% endblock %}
"""


# Register templates
app.jinja_loader = DictLoader({
    "base.html":          BASE_HTML,
    "home.html":          HOME_HTML,
    "signup.html":        SIGNUP_HTML,
    "signin.html":        SIGNIN_HTML,
    "dashboard.html":     DASHBOARD_HTML,
    "chatbot.html":       CHATBOT_HTML,
    "exercise.html":      EXERCISE_HTML,
    "cloud_kitchen.html": CLOUD_KITCHEN_HTML,
    "cart.html":          CART_HTML,
    "checkout.html":      CHECKOUT_HTML,
    "orders.html":        ORDERS_HTML,
    "order_bill.html":    ORDER_BILL_HTML,
    "thank_you.html":     THANK_YOU_HTML,
    "profile.html":       PROFILE_HTML,
})


# ============================================================
# 🧮 NUTRITION ESTIMATES
# ============================================================
def estimate_nutrition(user):
    age = float(user.get("age") or 30)
    h   = float(user.get("height_cm") or 165)
    w   = float(user.get("weight_kg") or 65)
    gender = (user.get("gender") or "Other").lower()
    activity = (user.get("activity_level") or "Moderately Active")
    goal = (user.get("fitness_goal") or "General Fitness")

    if gender == "male":
        bmr = 10 * w + 6.25 * h - 5 * age + 5
    else:
        bmr = 10 * w + 6.25 * h - 5 * age - 161

    factors = {"Sedentary": 1.2, "Lightly Active": 1.375,
               "Moderately Active": 1.55, "Very Active": 1.725}
    tdee = bmr * factors.get(activity, 1.4)

    if goal == "Weight Loss":        target = tdee - 400
    elif goal == "Weight Gain":      target = tdee + 400
    elif goal == "Muscle Building":  target = tdee + 200
    else:                            target = tdee

    protein_per_kg = {"Weight Loss": 1.6, "Muscle Building": 1.8,
                      "Weight Gain": 1.6, "Maintain Weight": 1.4,
                      "General Fitness": 1.2}.get(goal, 1.3)

    bmi = w / ((h / 100) ** 2) if h > 0 else 0
    return {"bmr": round(bmr), "target_calories": round(target),
            "protein_target": round(w * protein_per_kg), "bmi": round(bmi, 1)}


# ============================================================
# 🌐 ROUTES
# ============================================================
def _render(template_name, **ctx):
    template = app.jinja_env.get_template(template_name)
    # Keep the same template context as Flask's render_template(), including
    # context processors such as cart_count and any flashed messages.
    app.update_template_context(ctx)
    return template.render(**ctx)


@app.route("/")
def home():
    return _render("home.html")


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        form = request.form
        required = ["full_name", "email", "password", "confirm", "age", "gender",
                    "height_cm", "weight_kg", "fitness_goal", "activity_level",
                    "fitness_level", "available_time_min", "equipment",
                    "food_preference"]
        missing = [f for f in required if not (form.get(f) or "").strip()]
        if missing:
            return _render("signup.html", error="Please fill in all required fields.",
                           values=form, goals=FITNESS_GOALS, activities=ACTIVITY_LEVELS,
                           prefs=FOOD_PREFERENCES, genders=GENDER_OPTIONS,
                           fitness_levels=FITNESS_LEVELS,
                           equipment_options=EQUIPMENT_OPTIONS,
                           available_times=AVAILABLE_TIMES)
        if form["password"] != form["confirm"]:
            return _render("signup.html", error="Passwords do not match.",
                           values=form, goals=FITNESS_GOALS, activities=ACTIVITY_LEVELS,
                           prefs=FOOD_PREFERENCES, genders=GENDER_OPTIONS,
                           fitness_levels=FITNESS_LEVELS,
                           equipment_options=EQUIPMENT_OPTIONS,
                           available_times=AVAILABLE_TIMES)
        if len(form["password"]) < 8:
            return _render("signup.html", error="Password must be at least 8 characters.",
                           values=form, goals=FITNESS_GOALS, activities=ACTIVITY_LEVELS,
                           prefs=FOOD_PREFERENCES, genders=GENDER_OPTIONS,
                           fitness_levels=FITNESS_LEVELS,
                           equipment_options=EQUIPMENT_OPTIONS,
                           available_times=AVAILABLE_TIMES)

        conn = get_db()
        existing = conn.execute("SELECT id FROM users WHERE email=?",
                                (form["email"].strip().lower(),)).fetchone()
        if existing:
            return _render("signup.html", error="An account with that email already exists.",
                           values=form, goals=FITNESS_GOALS, activities=ACTIVITY_LEVELS,
                           prefs=FOOD_PREFERENCES, genders=GENDER_OPTIONS,
                           fitness_levels=FITNESS_LEVELS,
                           equipment_options=EQUIPMENT_OPTIONS,
                           available_times=AVAILABLE_TIMES)
        try:
            conn.execute(
                """INSERT INTO users (full_name, email, password_hash, age, gender,
                height_cm, weight_kg, fitness_goal, activity_level, food_preference,
                allergies, disliked_foods, fitness_level, available_time_min,
                equipment, injuries) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (form["full_name"].strip(), form["email"].strip().lower(),
                 generate_password_hash(form["password"]),
                 int(form["age"]) if form["age"].isdigit() else None,
                 form["gender"].strip(),
                 float(form["height_cm"]) if form["height_cm"] else None,
                 float(form["weight_kg"]) if form["weight_kg"] else None,
                 form["fitness_goal"].strip(), form["activity_level"].strip(),
                 form["food_preference"].strip(),
                 form.get("allergies", "").strip(),
                 form.get("disliked_foods", "").strip(),
                 form["fitness_level"].strip(),
                 int(form["available_time_min"]) if form["available_time_min"].isdigit() else 30,
                 form["equipment"].strip(), form.get("injuries", "").strip()))
            conn.commit()
        except Exception as e:
            return _render("signup.html", error=f"Signup failed: {e}",
                           values=form, goals=FITNESS_GOALS, activities=ACTIVITY_LEVELS,
                           prefs=FOOD_PREFERENCES, genders=GENDER_OPTIONS,
                           fitness_levels=FITNESS_LEVELS,
                           equipment_options=EQUIPMENT_OPTIONS,
                           available_times=AVAILABLE_TIMES)

        row = conn.execute("SELECT id FROM users WHERE email=?",
                           (form["email"].strip().lower(),)).fetchone()
        _finish_user_session()
        session.clear()  # keep user and administrator roles isolated in the browser session
        session["user_id"] = row["id"]
        _start_user_session(row["id"])
        session["rejected_foods"] = []
        session["current_meal"] = "morning"
        session["rejected_exercises"] = []
        session["current_session"] = "morning"
        return redirect(url_for("dashboard"))

    return _render("signup.html", error=None, values={},
                   goals=FITNESS_GOALS, activities=ACTIVITY_LEVELS,
                   prefs=FOOD_PREFERENCES, genders=GENDER_OPTIONS,
                   fitness_levels=FITNESS_LEVELS,
                   equipment_options=EQUIPMENT_OPTIONS,
                   available_times=AVAILABLE_TIMES)


@app.route("/signin", methods=["GET", "POST"])
def signin():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        conn = get_db()
        row = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if not row or not check_password_hash(row["password_hash"], password):
            return _render("signin.html", error="Invalid email or password.", email=email)
        session["user_id"] = row["id"]
        _start_user_session(row["id"])
        session["rejected_foods"] = []
        session["current_meal"] = "morning"
        session["rejected_exercises"] = []
        session["current_session"] = "morning"
        return redirect(url_for("dashboard"))
    return _render("signin.html", error=None, email="")



@app.route("/forgot-password", methods=["GET", "POST"])
def user_forgot_password():
    return _password_reset_page("user")


def _password_reset_page(role):
    message = demo_code = error = None
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        code = request.form.get("code", "").strip()
        new_password = request.form.get("new_password", "")
        table, field = ("users", "email") if role == "user" else ("admins", "username")
        row = get_db().execute(f"SELECT id FROM {table} WHERE {field}=?", (email,)).fetchone()
        if not row:
            error = "No matching account was found for that email."
        elif not code:
            demo_code = str(secrets.randbelow(900000) + 100000)
            expires = (datetime.now() + timedelta(minutes=10)).isoformat(timespec="seconds")
            conn = get_db()
            conn.execute("UPDATE password_reset_codes SET used=1 WHERE role=? AND account_id=? AND used=0", (role, row["id"]))
            conn.execute("INSERT INTO password_reset_codes(role,account_id,code_hash,expires_at) VALUES(?,?,?,?)",
                         (role, row["id"], generate_password_hash(demo_code), expires))
            conn.commit()
            print(f"[FITFOOD LOCAL RESET] {role} {email} verification code: {demo_code}")
            message = "Local-project verification code generated. It is shown here and printed in the terminal."
        else:
            reset = get_db().execute("SELECT * FROM password_reset_codes WHERE role=? AND account_id=? AND used=0 ORDER BY id DESC LIMIT 1",
                                     (role, row["id"])).fetchone()
            if not reset or datetime.fromisoformat(reset["expires_at"]) < datetime.now() or not check_password_hash(reset["code_hash"], code):
                error = "The verification code is invalid or expired. Request a new code."
            elif len(new_password) < 8:
                error = "Choose a password with at least 8 characters."
            else:
                conn = get_db()
                conn.execute(f"UPDATE {table} SET password_hash=? WHERE id=?", (generate_password_hash(new_password), row["id"]))
                conn.execute("UPDATE password_reset_codes SET used=1 WHERE id=?", (reset["id"],))
                conn.commit()
                return redirect(url_for("signin" if role == "user" else "admin_login"))
    return render_template_string("""<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"><title>Password Reset</title>
    <style>body{font-family:Arial;background:#f4f8f3;margin:0;display:grid;place-items:center;min-height:100vh;padding:18px;box-sizing:border-box}.panel{background:white;padding:28px;border-radius:16px;max-width:430px;width:100%;box-shadow:0 8px 30px #0001}input,button{box-sizing:border-box;width:100%;padding:12px;margin:7px 0 14px;border:1px solid #ccd8ce;border-radius:8px}button{background:#39875a;color:white;border:0;font-weight:bold}.msg{background:#e8f5eb;padding:12px;border-radius:8px}.err{color:#b42318}a{color:#245b45}</style></head><body><main class="panel">
    <h2>Reset {{role.title()}} Password</h2><p>Enter the registered email and request a one-time verification code.</p>
    {% if message %}<p class="msg">{{message}}</p>{% endif %}{% if demo_code %}<p class="msg"><b>Local demo verification code: {{demo_code}}</b></p>{% endif %}{% if error %}<p class="err">{{error}}</p>{% endif %}
    <form method="post"><label>Registered email</label><input type="email" name="email" required value="{{request.form.get('email','')}}">
    <button type="submit" name="request_code" value="1">Generate verification code</button><label>6-digit verification code</label><input name="code" inputmode="numeric" maxlength="6" placeholder="Enter code">
    <label>New password (minimum 8 characters)</label><input type="password" name="new_password" minlength="8" placeholder="New password"><button type="submit">Reset password</button></form>
    <a href="{{url_for('signin') if role == 'user' else url_for('admin_login')}}">Back to login</a></main></body></html>""",
        role=role, message=message, demo_code=demo_code, error=error)


@app.route("/admin/forgot-password", methods=["GET", "POST"])
def admin_forgot_password():
    return _password_reset_page("admin")

@app.route("/logout")
def logout():
    _finish_user_session()
    session.clear()
    return redirect(url_for("home"))


def _daily_nutrition_summary(user_id):
    """Return macros logged today and estimated exercise calories from history."""
    today = datetime.now().date().isoformat()
    rows = get_db().execute(
        "SELECT food_id, meal_type FROM food_diary WHERE user_id=? AND log_date=? ORDER BY id DESC",
        (user_id, today)).fetchall()
    totals = {"calories": 0, "protein": 0, "carbs": 0, "fat": 0, "entries": len(rows)}
    for row in rows:
        food = _fitfood_food(row["food_id"])
        if food:
            for key in ("calories", "protein", "carbs", "fat"):
                totals[key] += float(food.get(key, 0) or 0)

    burned_row = get_db().execute(
        "SELECT COALESCE(SUM(calories_burned),0) AS burned FROM exercise_completions "
        "WHERE user_id=? AND completed_date=?",
        (user_id, today)).fetchone()
    totals["exercise_calories_burned"] = int(burned_row["burned"] or 0)
    return totals


def _personal_goal_message(user, nutrition):
    goal = user.get("fitness_goal") or "General Fitness"
    target = nutrition["target_calories"]
    if goal == "Weight Loss":
        return (f"Your profile goal is weight loss. Your estimated daily energy target is about {target} kcal, "
                "based on the profile details and activity level you entered. Choose balanced meals with "
                "protein, fibre-rich vegetables and sensible portions. Progress varies by person; this is "
                "a planning estimate, not a promise of weight loss.")
    if goal == "Weight Gain":
        return (f"Your profile goal is healthy weight gain. Your estimated daily energy target is about {target} kcal. "
                "The meal suggestions prioritize balanced meals and adequate protein.")
    if goal == "Muscle Building":
        return (f"Your profile goal is muscle building. Your estimated daily energy target is about {target} kcal, "
                f"with a suggested protein target of {nutrition['protein_target']} g.")
    if goal == "Maintain Weight":
        return (f"Your profile goal is weight maintenance. Your estimated daily energy target is about {target} kcal.")
    return (f"Your profile goal is general fitness. Your estimated daily energy target is about {target} kcal.")


@app.route("/dashboard")
@login_required
def dashboard():
    user = current_user()
    if not user:
        return redirect(url_for("signin"))

    nutrition = estimate_nutrition(user)

    meals = {}
    for meal in MEAL_TIMES:
        count = len([f for f in FOOD_DATABASE
                     if f["meal"] == meal and _is_food_allowed_for_user(f, user)])
        meals[meal] = {"emoji": MEAL_LABELS[meal].split(" ")[0],
                       "label": " ".join(MEAL_LABELS[meal].split(" ")[1:]),
                       "foods_count": count}

    exercises = {}
    for s in EXERCISE_SESSIONS:
        count = len([e for e in EXERCISE_DATABASE
                     if e["session"] == s and _is_exercise_allowed_for_user(e, user)])
        exercises[s] = {"emoji": EXERCISE_LABELS[s].split(" ")[0],
                        "label": " ".join(EXERCISE_LABELS[s].split(" ")[1:]),
                        "exercises_count": count}

    conn = get_db()
    rows = conn.execute(
        "SELECT mh.meal_type, mh.recommended_at, mh.food_id "
        "FROM meal_history mh WHERE mh.user_id=? "
        "ORDER BY mh.recommended_at DESC LIMIT 8", (user["id"],)).fetchall()
    history = []
    for r in rows:
        food = next((f for f in FOOD_DATABASE if f["id"] == r["food_id"]), None)
        if not food: continue
        try:
            when = datetime.fromisoformat(r["recommended_at"]).strftime("%b %d, %H:%M")
        except Exception:
            when = r["recommended_at"]
        history.append({"icon": food["icon"], "name": food["name"],
                        "meal_label": MEAL_LABELS.get(r["meal_type"], r["meal_type"]),
                        "when": when})

    rows = conn.execute(
        "SELECT eh.session_type, eh.recommended_at, eh.exercise_id "
        "FROM exercise_history eh WHERE eh.user_id=? "
        "ORDER BY eh.recommended_at DESC LIMIT 8", (user["id"],)).fetchall()
    exercise_history = []
    for r in rows:
        ex = next((e for e in EXERCISE_DATABASE if e["id"] == r["exercise_id"]), None)
        if not ex: continue
        try:
            when = datetime.fromisoformat(r["recommended_at"]).strftime("%b %d, %H:%M")
        except Exception:
            when = r["recommended_at"]
        exercise_history.append({
            "icon": ex["icon"], "name": ex["name"],
            "session_label": EXERCISE_LABELS.get(r["session_type"], r["session_type"]),
            "when": when})

    order_count = conn.execute(
        "SELECT COUNT(*) c FROM orders WHERE user_id=?", (user["id"],)
    ).fetchone()["c"]

    nutrition_today = _daily_nutrition_summary(user["id"])
    nutrition_today["calories_remaining"] = max(0, nutrition["target_calories"] - int(nutrition_today["calories"]))
    goal_message = _personal_goal_message(user, nutrition)
    personalized_foods = {}
    for meal_key in ("morning", "afternoon", "evening"):
        options = recommend_foods_for_user(user, meal_key)
        if options:
            top = options[:min(4, len(options))]
            top_score = _score_food(top[0], user)
            shortlist = [f for f in top if _score_food(f, user) >= top_score - 0.12]
            personalized_foods[meal_key] = secrets.choice(shortlist or top)
    exercise_options = recommend_exercises_for_user(user, "morning")
    personalized_exercise = None
    if exercise_options:
        best_score = _score_exercise(exercise_options[0], user, "morning")
        exercise_shortlist = [e for e in exercise_options[:4]
                              if _score_exercise(e, user, "morning") >= best_score - 2]
        personalized_exercise = secrets.choice(exercise_shortlist or exercise_options[:4])
    return _render("dashboard.html", user=user, nutrition=nutrition,
                   nutrition_today=nutrition_today, goal_message=goal_message,
                   personalized_foods=personalized_foods,
                   personalized_exercise=personalized_exercise,
                   meals=meals, history=history,
                   exercises=exercises, exercise_history=exercise_history,
                   menu_count=len(_get_menu_items(active_only=True)), order_count=order_count)


@app.route("/chatbot")
@login_required
def chatbot():
    user = current_user()
    meal = request.args.get("meal", "").strip().lower()
    if meal in MEAL_TIMES:
        session["current_meal"] = meal
        session["rejected_foods"] = []
    current = session.get("current_meal", "morning")
    return _render("chatbot.html", user=user,
                   meal_label=MEAL_LABELS[current],
                   meal_buttons=[(m, MEAL_LABELS[m]) for m in MEAL_TIMES])


@app.route("/exercise-assistant")
@login_required
def exercise_assistant():
    user = current_user()
    sess = request.args.get("session", "").strip().lower()
    if sess in EXERCISE_SESSIONS:
        session["current_session"] = sess
        session["rejected_exercises"] = []
    current = session.get("current_session", "morning")
    return _render("exercise.html", user=user,
                   session_label=EXERCISE_LABELS[current],
                   session_buttons=[(s, EXERCISE_LABELS[s]) for s in EXERCISE_SESSIONS])


# ============================================================
# 🍱 CLOUD KITCHEN ROUTES
# ============================================================
@app.route("/cloud-kitchen")
def cloud_kitchen():
    category = request.args.get("category", "All").strip()
    search_q = request.args.get("q", "").strip().lower()

    all_items = _get_menu_items(active_only=True)
    categories = ["All"] + sorted({i["category"] for i in all_items})
    if category not in categories:
        category = "All"

    items = all_items
    if category != "All":
        items = [i for i in items if i["category"] == category]
    if search_q:
        items = [i for i in items
                 if search_q in i["name"].lower()
                 or search_q in i["description"].lower()
                 or search_q in i.get("ingredients", "").lower()]

    return _render("cloud_kitchen.html", items=items,
                   categories=categories,
                   current_category=category,
                   search_query=search_q)


@app.route("/cloud-kitchen/cart")
def ck_cart():
    cart = _get_cart()
    lines = _cart_lines(cart)
    stock_warnings = [f"{x['item']['name']} has only {x['item'].get('stock_qty',0)} package(s) available."
                      for x in lines if x['qty'] > int(x['item'].get('stock_qty') or 0)]
    totals = _cart_totals(cart)
    return _render("cart.html", lines=lines, totals=totals, stock_warnings=stock_warnings,
                   free_threshold=CK_FREE_DELIVERY_THRESHOLD)


@app.route("/cloud-kitchen/checkout", methods=["GET", "POST"])
@login_required
def ck_checkout():
    """Validate checkout, save the complete order atomically, then confirm it."""
    user = current_user()
    cart = _get_cart()

    if request.method == "GET" and not cart:
        return redirect(url_for("ck_cart"))

    if request.method == "POST":
        if not cart:
            return redirect(url_for("ck_cart"))

        lines = _cart_lines(cart)
        totals = _cart_totals(cart)
        for line in lines:
            available = int(line["item"].get("stock_qty") or 0)
            if available < int(line["qty"]):
                return _render("checkout.html", lines=lines, totals=totals, user=user,
                    slots=CK_DELIVERY_SLOTS,
                    error=f"Only {available} packages of {line['item']['name']} are available.")

        phone = (request.form.get("phone") or "").strip()
        address = (request.form.get("address") or "").strip()
        slot = (request.form.get("delivery_slot") or "").strip()
        notes = (request.form.get("notes") or "").strip()
        errors = []
        if not phone:
            errors.append("Phone number is required.")
        if not address:
            errors.append("Delivery address is required.")
        if slot not in CK_DELIVERY_SLOTS:
            errors.append("Please select a valid delivery slot.")
        if errors:
            return _render("checkout.html", lines=lines, totals=totals, user=user,
                           slots=CK_DELIVERY_SLOTS, error=" ".join(errors))

        if not lines:
            return _render("checkout.html", lines=lines, totals=totals, user=user,
                           slots=CK_DELIVERY_SLOTS, error="Your cart has no available items.")

        items_json = json.dumps([
            {"id": line["item"]["id"], "name": line["item"]["name"],
             "price": float(line["item"]["price"]), "qty": int(line["qty"]),
             "line_total": float(line["line_total"])}
            for line in lines
        ], ensure_ascii=False)
        order_number = "WK" + datetime.now().strftime("%y%m%d%H%M%S") + str(secrets.randbelow(900) + 100)

        conn = get_db()
        try:
            # One transaction: either the order and stock updates both save, or neither does.
            cur = conn.execute(
                """INSERT INTO orders
                   (user_id, order_number, items_json, subtotal, tax, delivery_fee,
                    total, address, phone, delivery_slot, notes, status, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Confirmed', CURRENT_TIMESTAMP)""",
                (int(user["id"]), order_number, items_json, float(totals["subtotal"]),
                 float(totals["tax"]), float(totals["delivery_fee"]), float(totals["total"]),
                 address, phone, slot, notes)
            )
            order_id = cur.lastrowid
            for line in lines:
                update = conn.execute(
                    """UPDATE menu_items
                       SET stock_qty=MAX(0, stock_qty-?), updated_at=CURRENT_TIMESTAMP
                       WHERE id=? AND stock_qty>=?""",
                    (int(line["qty"]), int(line["item"]["id"]), int(line["qty"]))
                )
                if update.rowcount != 1:
                    raise RuntimeError(f"Stock changed for {line['item']['name']}. Please try again.")
            conn.commit()

            # Verify the committed record before telling the customer it succeeded.
            saved = conn.execute(
                "SELECT id, user_id, order_number FROM orders WHERE id=?",
                (order_id,)
            ).fetchone()
            if not saved or int(saved["user_id"]) != int(user["id"]):
                raise RuntimeError("The saved order could not be verified.")
        except Exception as exc:
            conn.rollback()
            app.logger.exception("Checkout order save failed for user_id=%s", user.get("id"))
            return _render("checkout.html", lines=lines, totals=totals, user=user,
                           slots=CK_DELIVERY_SLOTS,
                           error=f"Your order was not confirmed because it could not be saved: {exc}")

        # Clear cart only after the database confirms the committed order.
        session["cart"] = {}
        session.modified = True
        return redirect(url_for("ck_order_thanks", order_number=order_number))

    lines = _cart_lines(cart)
    totals = _cart_totals(cart)
    return _render("checkout.html", lines=lines, totals=totals,
                   user=user, slots=CK_DELIVERY_SLOTS, error=None)


def _order_num(value, default=0):
    try:
        return float(value) if value not in (None, "") else float(default)
    except (TypeError, ValueError):
        return float(default)


def _order_int(value, default=1):
    try:
        return max(1, int(float(value)))
    except (TypeError, ValueError):
        return default


def _normalise_order_items(raw):
    """Accept current JSON and common legacy order-item formats safely."""
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except (TypeError, ValueError):
            parsed = [{"name": raw, "qty": 1, "price": 0}]
    else:
        parsed = raw
    if isinstance(parsed, dict):
        parsed = parsed.get("items", [parsed])
    if not isinstance(parsed, list):
        parsed = []
    result = []
    for line in parsed:
        if isinstance(line, str):
            line = {"name": line, "qty": 1, "price": 0}
        if not isinstance(line, dict):
            continue
        name = (line.get("name") or line.get("item_name") or
                line.get("food_name") or line.get("title") or "Food item")
        qty = _order_int(line.get("qty", line.get("quantity", 1)))
        price = _order_num(line.get("price", line.get("unit_price", 0)))
        line_total = _order_num(line.get("line_total", line.get("total", price * qty)), price * qty)
        result.append({"name": str(name), "qty": qty, "price": price, "line_total": line_total})
    return result


def _order_belongs_to_user(order_row, user):
    """Check ownership across current numeric IDs and legacy email-based rows."""
    if not order_row or not user:
        return False
    owner = str(order_row.get("user_id") or "").strip()
    if owner == str(user.get("id")) or (owner.isdigit() and int(owner) == int(user.get("id"))):
        return True
    email = str(user.get("email") or "").strip().lower()
    for key in ("user_email", "customer_email", "email", "customer"):
        value = str(order_row.get(key) or "").strip().lower()
        if email and value == email:
            return True
    return bool(email and owner.lower() == email)


@app.route("/cloud-kitchen/orders")
@login_required
def ck_orders():
    user = current_user()
    if not user:
        return redirect(url_for("signin"))
    try:
        conn = get_db()
        cols = {row[1] for row in conn.execute("PRAGMA table_info(orders)").fetchall()}
        if not {"id", "user_id"}.issubset(cols):
            raise RuntimeError("The orders table is missing required columns. Restart FitFood to run its database upgrade.")

        # Match current numeric user IDs and legacy databases that stored the
        # customer's email in user_id/customer_email/user_email instead.
        owner_terms = ["CAST(user_id AS TEXT)=?", "CAST(user_id AS INTEGER)=?"]
        params = [str(user["id"]), int(user["id"])]
        for legacy_col in ("user_email", "customer_email", "email", "customer"):
            if legacy_col in cols:
                owner_terms.append(f"lower(CAST({legacy_col} AS TEXT))=lower(?)")
                params.append(user.get("email", ""))
        if "customer_id" in cols:
            owner_terms.append("CAST(customer_id AS TEXT)=?")
            params.append(str(user["id"]))
        query = "SELECT * FROM orders WHERE (" + " OR ".join(owner_terms) + ") ORDER BY COALESCE(created_at,'') DESC, id DESC"
        rows = conn.execute(query, tuple(params)).fetchall()

        orders = []
        for row in rows:
            r = dict(row)
            raw_items = r.get("items_json") or r.get("items") or r.get("order_items") or r.get("food_items") or r.get("products") or "[]"
            items = _normalise_order_items(raw_items)
            try:
                created = datetime.fromisoformat(str(r.get("created_at") or "").replace("Z", "+00:00")).strftime("%b %d, %Y · %H:%M")
            except (TypeError, ValueError):
                created = str(r.get("created_at") or "Date unavailable")
            subtotal = _order_num(r.get("subtotal"), sum(x["line_total"] for x in items))
            tax = _order_num(r.get("tax"), round(subtotal * CK_GST_RATE, 2))
            delivery = _order_num(r.get("delivery_fee"), 0)
            total = _order_num(r.get("total"), subtotal + tax + delivery)
            raw_status = str(r.get("status") or "Confirmed").strip().lower().replace("_", " ")
            status = {"out for delivery": "Out for Delivery", "preparing": "Preparing",
                      "delivered": "Delivered", "cancelled": "Cancelled",
                      "canceled": "Cancelled", "confirmed": "Confirmed",
                      "placed": "Confirmed", "shipped": "Out for Delivery"}.get(raw_status, raw_status.title())
            order_no = str(r.get("order_number") or f"FF-{r.get('id')}")
            orders.append({"id": r.get("id"), "order_number": order_no, "items": items,
                "subtotal": subtotal, "tax": tax, "delivery_fee": delivery, "total": total,
                "address": r.get("address") or "—", "phone": r.get("phone") or "—",
                "delivery_slot": r.get("delivery_slot") or "—", "notes": r.get("notes") or "",
                "status": status, "created_at": created})

        just_placed = request.args.get("just_placed", "")
        return _render("orders.html", orders=orders, just_placed=just_placed, error=None)
    except Exception as exc:
        app.logger.exception("My Orders page failed for user_id=%s", user.get("id"))
        return _render("orders.html", orders=[], just_placed="",
            error=f"My Orders could not read the database ({type(exc).__name__}: {exc}). Check the database path printed in the terminal.")


@app.route("/cloud-kitchen/thanks/<order_number>")
@login_required
def ck_order_thanks(order_number):
    """Friendly thank-you page shown right after a successful order.
    Never raises — even if the order row can't be found, we still show
    a warm confirmation so the user never sees a server error."""
    user = current_user()

    order_row = None
    try:
        order_row = _get_order_by_number(order_number)
    except Exception:
        order_row = None

    # A confirmation must refer to a real, committed order owned by this user.
    if not order_row:
        return redirect(url_for("ck_orders"))
    if not _order_belongs_to_user(order_row, user):
        return redirect(url_for("ck_orders"))

    if order_row:
        total = order_row.get("total") or 0
        delivery_slot = order_row.get("delivery_slot") or "—"
        address = order_row.get("address") or "—"
    else:
        total = 0
        delivery_slot = "—"
        address = "—"

    return _render("thank_you.html",
                   order_number=order_number,
                   total=total,
                   delivery_slot=delivery_slot,
                   address=address)


@app.route("/cloud-kitchen/order/<order_number>")
@login_required
def ck_order_bill(order_number):
    user = current_user()
    try:
        order_row = _get_order_by_number(order_number)
        if not order_row:
            return _render("orders.html", orders=[], just_placed="", error="Order not found."), 404
        if not _order_belongs_to_user(order_row, user):
            return redirect(url_for("ck_orders"))
        raw_items = (order_row.get("items_json") or order_row.get("items") or
                     order_row.get("order_items") or order_row.get("food_items") or
                     order_row.get("products") or "[]")
        normalized = _normalise_order_items(raw_items)
        raw_date = order_row.get("created_at") or ""
        try: when = datetime.fromisoformat(raw_date).strftime("%b %d, %Y · %H:%M")
        except (TypeError, ValueError): when = raw_date or "Date unavailable"
        subtotal = _order_num(order_row.get("subtotal"), sum(x["line_total"] for x in normalized))
        tax = _order_num(order_row.get("tax"), 0)
        if tax == 0 and subtotal: tax = round(subtotal * CK_GST_RATE, 2)
        delivery = _order_num(order_row.get("delivery_fee"), 0)
        total = _order_num(order_row.get("total"), subtotal + tax + delivery)
        order = {"order_number": order_row.get("order_number") or order_number, "items": normalized,
            "subtotal": subtotal, "tax": tax, "delivery_fee": delivery, "total": total,
            "address": order_row.get("address") or "—", "phone": order_row.get("phone") or "—",
            "delivery_slot": order_row.get("delivery_slot") or "—", "notes": order_row.get("notes") or "",
            "status": order_row.get("status") or "Confirmed", "created_at": when}
        return _render("order_bill.html", order=order, user=user)
    except Exception:
        app.logger.exception("Bill page failed for order=%s", order_number)
        return _render("orders.html", orders=[], just_placed="",
                       error="The bill could not be displayed. Please return to My Orders and try again."), 500


@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    user = current_user()
    if not user:
        return redirect(url_for("signin"))

    if request.method == "POST":
        form = request.form
        conn = get_db()
        try:
            conn.execute(
                """UPDATE users SET full_name=?, email=?, age=?, gender=?,
                   height_cm=?, weight_kg=?, fitness_goal=?, activity_level=?,
                   food_preference=?, allergies=?, disliked_foods=?,
                   fitness_level=?, available_time_min=?, equipment=?, injuries=?
                   WHERE id=?""",
                (form["full_name"].strip(), form["email"].strip().lower(),
                 int(form["age"]) if form.get("age") else None,
                 form.get("gender", "").strip(),
                 float(form["height_cm"]) if form.get("height_cm") else None,
                 float(form["weight_kg"]) if form.get("weight_kg") else None,
                 form.get("fitness_goal", "").strip(),
                 form.get("activity_level", "").strip(),
                 form.get("food_preference", "").strip(),
                 form.get("allergies", "").strip(),
                 form.get("disliked_foods", "").strip(),
                 form.get("fitness_level", "").strip(),
                 int(form["available_time_min"]) if form.get("available_time_min") else 30,
                 form.get("equipment", "").strip(),
                 form.get("injuries", "").strip(),
                 user["id"]))
            conn.commit()
            user = current_user()
            return _render("profile.html", user=user, saved=True, error=None,
                           goals=FITNESS_GOALS, activities=ACTIVITY_LEVELS,
                           prefs=FOOD_PREFERENCES, genders=GENDER_OPTIONS,
                           fitness_levels=FITNESS_LEVELS,
                           equipment_options=EQUIPMENT_OPTIONS,
                           available_times=AVAILABLE_TIMES)
        except Exception as e:
            return _render("profile.html", user=user, saved=False,
                           error=f"Could not save: {e}",
                           goals=FITNESS_GOALS, activities=ACTIVITY_LEVELS,
                           prefs=FOOD_PREFERENCES, genders=GENDER_OPTIONS,
                           fitness_levels=FITNESS_LEVELS,
                           equipment_options=EQUIPMENT_OPTIONS,
                           available_times=AVAILABLE_TIMES)

    return _render("profile.html", user=user, saved=False, error=None,
                   goals=FITNESS_GOALS, activities=ACTIVITY_LEVELS,
                   prefs=FOOD_PREFERENCES, genders=GENDER_OPTIONS,
                   fitness_levels=FITNESS_LEVELS,
                   equipment_options=EQUIPMENT_OPTIONS,
                   available_times=AVAILABLE_TIMES)


# ============================================================
# 🍽️ FOOD APIs
# ============================================================
def _food_to_json(food, user):
    goal = user.get("fitness_goal") or "General Fitness"
    why = []
    if goal in food.get("goals", []): why.append(f"suits your {goal.lower()} goal")
    if goal == "Muscle Building" and food["protein"] >= 15:
        why.append(f"high in protein ({food['protein']}g)")
    if goal == "Weight Loss" and food["calories"] <= 300:
        why.append("light on calories")
    if goal == "Weight Gain" and food["calories"] >= 300:
        why.append("calorie-dense for healthy weight gain")
    if not why: why.append("balanced macros for a healthy daily meal")
    prep = "Simple to prepare — cook or assemble with minimal oil and fresh ingredients."
    return {"id": food["id"], "name": food["name"], "icon": food["icon"],
            "category": food["category"],
            "meal": MEAL_LABELS.get(food["meal"], food["meal"]),
            "calories": food["calories"], "protein": food["protein"],
            "carbs": food["carbs"], "fat": food["fat"],
            "ingredients": food["ingredients"], "image_url": _fitfood_image(food),
            "why": "; ".join(why).capitalize() + ".", "prep": prep}


def _pick_food(user, meal, excluded):
    # Avoid foods shown in this browser session AND the user's recent history,
    # so logging in again does not immediately repeat the same suggestions.
    recent_list = []
    try:
        rows = get_db().execute(
            "SELECT food_id FROM meal_history WHERE user_id=? AND meal_type=? "
            "ORDER BY recommended_at DESC, id DESC LIMIT 8",
            (user["id"], meal)).fetchall()
        recent_list = [int(r["food_id"]) for r in rows]
    except Exception:
        recent_list = []
    recent_ids = set(recent_list)
    blocked = {int(x) for x in (excluded or [])} | recent_ids
    candidates = recommend_foods_for_user(user, meal, blocked)
    if not candidates:
        # If the catalogue is small, allow older options again but never repeat
        # the two most recently served foods.
        fallback_block = {int(x) for x in (excluded or [])} | set(recent_list[:2])
        candidates = recommend_foods_for_user(user, meal, fallback_block)
    if not candidates:
        return None
    # Preserve personalization: randomly choose among the top-scoring group,
    # rather than always returning the exact same highest-ranked food.
    top_score = _score_food(candidates[0], user)
    shortlist = [f for f in candidates
                 if _score_food(f, user) >= top_score - 0.12][:min(5, len(candidates))]
    return secrets.choice(shortlist or candidates)


def _log_meal_history(user_id, food_id, meal):
    conn = get_db()
    conn.execute("INSERT INTO meal_history (user_id, food_id, meal_type) VALUES (?,?,?)",
                 (user_id, food_id, meal))
    conn.commit()


@app.route("/api/recommend", methods=["POST"])
@login_required
def api_recommend():
    user = current_user()
    data = request.get_json(silent=True) or {}
    meal = (data.get("meal") or session.get("current_meal") or "morning").lower()
    if meal not in MEAL_TIMES: meal = "morning"
    rejected = set(session.get("rejected_foods") or [])
    food = _pick_food(user, meal, rejected)
    if not food:
        return jsonify({"ok": False, "error": "You've seen all suitable recent options for this meal. Try another meal or come back later."})
    session["current_meal"] = meal
    session["rejected_foods"] = list(rejected | {food["id"]})
    session.modified = True
    _log_meal_history(user["id"], food["id"], meal)
    return jsonify({"ok": True, "meal": meal, "meal_label": MEAL_LABELS[meal],
                    "food": _food_to_json(food, user)})


@app.route("/api/change_food", methods=["POST"])
@login_required
def api_change_food():
    user = current_user()
    meal = session.get("current_meal", "morning")
    rejected = set(session.get("rejected_foods") or [])
    food = _pick_food(user, meal, rejected)
    if not food:
        session["rejected_foods"] = []
        return jsonify({"ok": False, "error": "We've shown every suitable option."})
    session["rejected_foods"] = list(rejected | {food["id"]})
    session.modified = True
    _log_meal_history(user["id"], food["id"], meal)
    return jsonify({"ok": True, "food": _food_to_json(food, user)})


@app.route("/api/set_meal", methods=["POST"])
@login_required
def api_set_meal():
    data = request.get_json(silent=True) or {}
    meal = (data.get("meal") or "").lower()
    if meal in MEAL_TIMES:
        session["current_meal"] = meal
        session["rejected_foods"] = []
        session.modified = True
        return jsonify({"ok": True, "meal": meal})
    return jsonify({"ok": False}), 400


@app.route("/api/food-diary/log", methods=["POST"])
@login_required
def api_food_diary_log():
    data = request.get_json(silent=True) or {}
    try:
        food_id = int(data.get("food_id"))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Invalid food selection."}), 400
    food = _fitfood_food(food_id)
    if not food:
        return jsonify({"ok": False, "error": "Food was not found."}), 404
    meal_type = {"morning": "Breakfast", "afternoon": "Lunch",
                 "evening": "Snack", "night": "Dinner"}.get(food["meal"], "Snack")
    today = datetime.now().date().isoformat()
    conn = get_db()
    conn.execute(
        "INSERT INTO food_diary(user_id,food_id,meal_type,log_date) VALUES(?,?,?,?)",
        (current_user()["id"], food_id, meal_type, today))
    conn.commit()
    return jsonify({"ok": True, "message": f"{food['name']} added to today's Food Diary."})


@app.route("/api/chat", methods=["POST"])
@login_required
def api_chat():
    user = current_user()
    data = request.get_json(silent=True) or {}
    text = (data.get("message") or "").strip()
    if not text:
        return jsonify({"ok": False, "error": "Empty message."})

    disliked = detect_dislike(text)
    if disliked:
        existing = user.get("disliked_foods") or ""
        parts = [p.strip() for p in existing.split(",") if p.strip()]
        if disliked.lower() not in [p.lower() for p in parts]:
            parts.append(disliked)
            conn = get_db()
            conn.execute("UPDATE users SET disliked_foods=? WHERE id=?",
                         (", ".join(parts), user["id"]))
            conn.commit()
            user = current_user()
        reply = (f"No problem — I'll avoid anything containing \"{disliked}\" "
                 f"from now on. Here's another option:")
    elif detect_change_request(text):
        reply = "Sure! Here's a different option for you:"
    else:
        reply = ""

    meal = detect_meal(text, default=session.get("current_meal", "morning"))
    session["current_meal"] = meal

    rejected = set(session.get("rejected_foods") or [])
    food = _pick_food(user, meal, rejected)
    if not food:
        return jsonify({"ok": False,
                        "reply": "You've seen the suitable recent options for this meal. Choose another meal, or try again later.",
                        "meal_label": MEAL_LABELS[meal]})

    session["rejected_foods"] = list(rejected | {food["id"]})
    session.modified = True
    _log_meal_history(user["id"], food["id"], meal)

    if not reply:
        reply = f"Here's a great option for {MEAL_LABELS[meal].split(' ',1)[1].lower()}:"
    return jsonify({"ok": True, "reply": reply, "meal_label": MEAL_LABELS[meal],
                    "food": _food_to_json(food, user)})


# ============================================================
# 💪 EXERCISE APIs
# ============================================================
def _exercise_to_json(exercise, user):
    weight = float(user.get("weight_kg") or 65)
    calories_burned = round(exercise["calories_per_min"] * exercise["duration_min"] * (weight / 70.0))
    goal = user.get("fitness_goal") or "General Fitness"
    why = []
    if goal in exercise.get("goals", []): why.append(f"suits your {goal.lower()} goal")
    if exercise.get("category", "").startswith("Cardio") and goal == "Weight Loss":
        why.append("burns calories efficiently")
    if "Strength" in exercise.get("category", "") and goal in ("Muscle Building", "Weight Gain"):
        why.append("builds strength and muscle")
    if "Yoga" in exercise.get("category", "") or "Relaxation" in exercise.get("category", ""):
        why.append("gentle on joints and great for recovery")
    if not why: why.append("a balanced choice for your current fitness level")
    return {"id": exercise["id"], "name": exercise["name"], "icon": exercise["icon"],
            "category": exercise["category"],
            "session": EXERCISE_LABELS.get(exercise["session"], exercise["session"]),
            "muscles": exercise["muscles"], "duration_min": exercise["duration_min"],
            "intensity": exercise["intensity"], "difficulty": exercise["difficulty"],
            "equipment": exercise["equipment"], "calories_burned": calories_burned,
            "how_to": exercise["how_to"], "cautions": exercise["cautions"],
            "why": "; ".join(why).capitalize() + "."}


def _pick_exercise(user, session_type, excluded):
    candidates = recommend_exercises_for_user(user, session_type, excluded)
    return candidates[0] if candidates else None


def _log_exercise_history(user_id, exercise_id, session_type):
    conn = get_db()
    conn.execute("INSERT INTO exercise_history (user_id, exercise_id, session_type) VALUES (?,?,?)",
                 (user_id, exercise_id, session_type))
    conn.commit()


@app.route("/api/exercise/recommend", methods=["POST"])
@login_required
def api_exercise_recommend():
    user = current_user()
    data = request.get_json(silent=True) or {}
    sess = (data.get("session") or session.get("current_session") or "morning").lower()
    if sess not in EXERCISE_SESSIONS: sess = "morning"
    rejected = set(session.get("rejected_exercises") or [])
    ex = _pick_exercise(user, sess, rejected)
    if not ex:
        session["rejected_exercises"] = []
        ex = _pick_exercise(user, sess, set())
    if not ex:
        return jsonify({"ok": False, "error": "No suitable exercise found."})
    session["current_session"] = sess
    session["rejected_exercises"] = list(rejected | {ex["id"]})
    session.modified = True
    _log_exercise_history(user["id"], ex["id"], sess)
    return jsonify({"ok": True, "session": sess,
                    "session_label": EXERCISE_LABELS[sess],
                    "exercise": _exercise_to_json(ex, user)})


@app.route("/api/exercise/change", methods=["POST"])
@login_required
def api_exercise_change():
    user = current_user()
    sess = session.get("current_session", "morning")
    rejected = set(session.get("rejected_exercises") or [])
    ex = _pick_exercise(user, sess, rejected)
    if not ex:
        session["rejected_exercises"] = []
        return jsonify({"ok": False, "error": "We've shown every suitable option."})
    session["rejected_exercises"] = list(rejected | {ex["id"]})
    session.modified = True
    _log_exercise_history(user["id"], ex["id"], sess)
    return jsonify({"ok": True, "exercise": _exercise_to_json(ex, user)})


@app.route("/api/exercise/set_session", methods=["POST"])
@app.route("/api/exercise_set_session", methods=["POST"])
@login_required
def api_exercise_set_session():
    data = request.get_json(silent=True) or {}
    sess = (data.get("session") or "").lower()
    if sess in EXERCISE_SESSIONS:
        session["current_session"] = sess
        session["rejected_exercises"] = []
        session.modified = True
        return jsonify({"ok": True, "session": sess})
    return jsonify({"ok": False}), 400


@app.route("/api/exercise/chat", methods=["POST"])
@login_required
def api_exercise_chat():
    user = current_user()
    data = request.get_json(silent=True) or {}
    text = (data.get("message") or "").strip()
    if not text:
        return jsonify({"ok": False, "error": "Empty message."})

    injuries = detect_injury(text)
    if injuries:
        existing = user.get("injuries") or ""
        parts = [p.strip().lower() for p in existing.split(",") if p.strip()]
        added = []
        for inj in injuries:
            if inj not in parts:
                parts.append(inj); added.append(inj)
        if added:
            conn = get_db()
            conn.execute("UPDATE users SET injuries=? WHERE id=?",
                         (", ".join(parts), user["id"]))
            conn.commit()
            user = current_user()
        reply_prefix = ("Got it — I'll avoid exercises that stress your "
                        + ", ".join(injuries) + ". Here's a safe option:")
    elif detect_change_request(text):
        reply_prefix = "Sure! Here's a different exercise for you:"
    else:
        reply_prefix = ""

    sess = detect_exercise_session(text, default=session.get("current_session", "morning"))
    session["current_session"] = sess

    rejected = set(session.get("rejected_exercises") or [])
    ex = _pick_exercise(user, sess, rejected)
    if not ex:
        session["rejected_exercises"] = []
        ex = _pick_exercise(user, sess, set())
    if not ex:
        return jsonify({"ok": False,
                        "reply": "I couldn't find a suitable exercise for that session.",
                        "session_label": EXERCISE_LABELS[sess]})

    session["rejected_exercises"] = list(rejected | {ex["id"]})
    session.modified = True
    _log_exercise_history(user["id"], ex["id"], sess)

    reply = reply_prefix or f"Here's a great option for your {EXERCISE_LABELS[sess].split(' ',1)[1].lower()}:"
    return jsonify({"ok": True, "reply": reply,
                    "session_label": EXERCISE_LABELS[sess],
                    "exercise": _exercise_to_json(ex, user)})


# ============================================================
# 🍱 CLOUD KITCHEN APIs
# ============================================================
@app.route("/api/exercise/complete", methods=["POST"])
@login_required
def api_exercise_complete():
    data = request.get_json(silent=True) or {}
    try:
        exercise_id = int(data.get("exercise_id"))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Invalid exercise selection."}), 400
    user = current_user()
    exercise = next((e for e in EXERCISE_DATABASE if int(e["id"]) == exercise_id), None)
    if not exercise or not _is_exercise_allowed_for_user(exercise, user):
        return jsonify({"ok": False, "error": "This exercise is not available for your profile."}), 404
    today = datetime.now().date().isoformat()
    weight = float(user.get("weight_kg") or 65)
    calories = round(exercise["calories_per_min"] * exercise["duration_min"] * (weight / 70.0))
    try:
        get_db().execute(
            "INSERT INTO exercise_completions(user_id,exercise_id,duration_min,calories_burned,completed_date) "
            "VALUES(?,?,?,?,?)",
            (user["id"], exercise_id, exercise["duration_min"], calories, today))
        get_db().commit()
        return jsonify({"ok": True, "message": "Workout marked complete.",
                        "calories_burned": calories})
    except sqlite3.IntegrityError:
        return jsonify({"ok": True, "message": "This workout is already logged for today.",
                        "calories_burned": calories, "already_logged": True})


@app.route("/api/cart", methods=["GET"])
def api_cart():
    cart = _get_cart()
    lines = _cart_lines(cart)
    totals = _cart_totals(cart)
    return jsonify({
        "ok": True,
        "items": [{"id": l["item"]["id"], "name": l["item"]["name"],
                   "qty": l["qty"], "price": l["item"]["price"],
                   "line_total": l["line_total"]} for l in lines],
        "totals": totals,
        "count": totals["item_count"]})


@app.route("/api/cart/add", methods=["POST"])
def api_cart_add():
    data = request.get_json(silent=True) or {}
    try:
        item_id = int(data.get("item_id"))
        qty = max(1, int(data.get("qty", 1)))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Invalid item."}), 400

    item = _menu_by_id(item_id)
    if not item:
        return jsonify({"ok": False, "error": "Menu item not found."}), 404
    if int(item.get("stock_qty") or 0) <= 0:
        return jsonify({"ok": False, "error": "This food is currently out of stock."}), 409

    cart = _get_cart()
    wanted = cart.get(item_id, 0) + qty
    if wanted > int(item.get("stock_qty") or 0):
        return jsonify({"ok": False, "error": f"Only {item.get('stock_qty',0)} packages are available."}), 409
    cart[item_id] = wanted
    _save_cart(cart)
    return jsonify({"ok": True, "count": sum(cart.values()), "qty": cart[item_id]})


@app.route("/api/cart/update", methods=["POST"])
def api_cart_update():
    data = request.get_json(silent=True) or {}
    try:
        item_id = int(data.get("item_id"))
        qty = int(data.get("qty", 1))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Invalid input."}), 400

    cart = _get_cart()
    if qty <= 0:
        cart.pop(item_id, None)
        _save_cart(cart)
        return jsonify({"ok": True, "removed": True, "count": sum(cart.values())})

    item = _menu_by_id(item_id)
    if not item:
        return jsonify({"ok": False, "error": "Menu item not found."}), 404

    if qty > int(item.get("stock_qty") or 0):
        return jsonify({"ok": False, "error": f"Only {item.get('stock_qty',0)} packages are available."}), 409
    cart[item_id] = qty
    _save_cart(cart)
    return jsonify({"ok": True, "qty": qty, "line_total": item["price"] * qty,
                    "count": sum(cart.values()), "totals": _cart_totals(cart)})


@app.route("/api/cart/remove", methods=["POST"])
def api_cart_remove():
    data = request.get_json(silent=True) or {}
    try:
        item_id = int(data.get("item_id"))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Invalid input."}), 400
    cart = _get_cart()
    cart.pop(item_id, None)
    _save_cart(cart)
    return jsonify({"ok": True, "count": sum(cart.values()),
                    "totals": _cart_totals(cart)})


@app.route("/api/cart/clear", methods=["POST"])
def api_cart_clear():
    session["cart"] = {}
    session.modified = True
    return jsonify({"ok": True, "count": 0})


@app.route("/api/order/place", methods=["POST"])
@login_required
def api_order_place():
    user = current_user()
    data = request.get_json(silent=True) or {}
    cart = _get_cart()
    if not cart:
        return jsonify({"ok": False, "error": "Cart is empty."}), 400

    phone = (data.get("phone") or "").strip()
    address = (data.get("address") or "").strip()
    slot = (data.get("delivery_slot") or "").strip()
    notes = (data.get("notes") or "").strip()
    if not phone or not address or slot not in CK_DELIVERY_SLOTS:
        return jsonify({"ok": False, "error": "Missing required fields."}), 400

    lines = _cart_lines(cart)
    if not lines:
        return jsonify({"ok": False, "error": "The selected menu items are no longer available."}), 409
    for line in lines:
        available = int(line["item"].get("stock_qty") or 0)
        if available < int(line["qty"]):
            return jsonify({"ok": False, "error": f"Only {available} packages of {line['item']['name']} are available."}), 409
    totals = _cart_totals(cart)
    items_json = json.dumps([
        {"id": l["item"]["id"], "name": l["item"]["name"],
         "price": l["item"]["price"], "qty": l["qty"],
         "line_total": l["line_total"]} for l in lines])
    order_number = "WK" + datetime.now().strftime("%y%m%d%H%M%S") + str(secrets.randbelow(900) + 100)

    conn = get_db()
    try:
        cur = conn.execute(
            """INSERT INTO orders (user_id, order_number, items_json, subtotal,
               tax, delivery_fee, total, address, phone, delivery_slot, notes, status)
               VALUES (?,?,?,?,?,?,?,?,?,?,?, 'Confirmed')""",
            (user["id"], order_number, items_json,
             totals["subtotal"], totals["tax"], totals["delivery_fee"], totals["total"],
             address, phone, slot, notes))
        order_id = cur.lastrowid
        for line in lines:
            conn.execute("UPDATE menu_items SET stock_qty=MAX(0,stock_qty-?), updated_at=CURRENT_TIMESTAMP WHERE id=?",
                         (line["qty"], line["item"]["id"]))
        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        app.logger.exception("Order save failed")
        return jsonify({"ok": False, "error": "The order could not be saved. Please check the database and try again."}), 500

    session["cart"] = {}
    session.modified = True

    return jsonify({"ok": True, "order_id": order_id,
                    "order_number": order_number, "total": totals["total"],
                    "orders_url": url_for("ck_orders"),
                    "confirmation_url": url_for("ck_order_thanks", order_number=order_number),
                    "bill_url": url_for("ck_order_bill", order_number=order_number)})






# ============================================================
# FITFOOD MODULE — FOOD LIBRARY, FAVOURITES & DAILY FOOD DIARY
# These features share the same Flask app, user accounts and SQLite database.
# ============================================================
FITFOOD_FOOD_IMAGES = [
    "https://images.unsplash.com/photo-1512621776951-a57141f2eefd?auto=format&fit=crop&w=900&q=85",
    "https://images.unsplash.com/photo-1547592180-85f173990554?auto=format&fit=crop&w=900&q=85",
    "https://images.unsplash.com/photo-1490645935967-10de6ba17061?auto=format&fit=crop&w=900&q=85",
    "https://images.unsplash.com/photo-1546069901-ba9599a7e63c?auto=format&fit=crop&w=900&q=85",
    "https://images.unsplash.com/photo-1498837167922-ddd27525d352?auto=format&fit=crop&w=900&q=85",
    "https://images.unsplash.com/photo-1512621776951-a57141f2eefd?auto=format&fit=crop&w=900&q=85",
    "https://images.unsplash.com/photo-1505576399274-565b52d4ac71?auto=format&fit=crop&w=900&q=85",
    "https://images.unsplash.com/photo-1490474418585-ba9bad8fd0ea?auto=format&fit=crop&w=900&q=85",
    "https://images.unsplash.com/photo-1488477181946-6428a0291777?auto=format&fit=crop&w=900&q=85",
    "https://images.unsplash.com/photo-1603894584373-5ac82b2ae398?auto=format&fit=crop&w=900&q=85",
    "https://images.unsplash.com/photo-1601050690597-df0568f70950?auto=format&fit=crop&w=900&q=85",
    "https://images.unsplash.com/photo-1547592180-85f173990554?auto=format&fit=crop&w=900&q=85",
]

def _fitfood_food(food_id):
    return next((f for f in FOOD_DATABASE if int(f["id"]) == int(food_id)), None)

def _fitfood_image(food):
    # Admin-supplied photo takes priority; fallback is a static JPG photograph.
    supplied = (food.get("image_url") or "").strip()
    if supplied.startswith(("https://", "http://")) and not supplied.lower().endswith(".gif"):
        return supplied
    return _cloud_kitchen_image(food.get("name"))

@app.route("/foods")
@login_required
def food_library():
    user = current_user()
    q = request.args.get("q", "").strip().lower()
    meal = request.args.get("meal", "")
    items = [f for f in FOOD_DATABASE if _is_food_allowed_for_user(f, user)]
    if q:
        items = [f for f in items if q in f["name"].lower() or q in f.get("ingredients", "").lower()]
    if meal in MEAL_TIMES:
        items = [f for f in items if f["meal"] == meal]
    conn = get_db()
    favs = {r["food_id"] for r in conn.execute("SELECT food_id FROM food_favorites WHERE user_id=?", (user["id"],)).fetchall()}
    return render_template_string("""<!doctype html><html><head><meta name='viewport' content='width=device-width, initial-scale=1'><title>Healthy Foods - FitFood</title><style>
    body{font-family:Arial;background:#f4f8f3;color:#26382b;margin:0;padding:22px}.wrap{max-width:1150px;margin:auto}.top a,.btn{background:#39875a;color:white;padding:10px 14px;border-radius:8px;text-decoration:none;border:0;cursor:pointer}.filters{display:flex;gap:10px;flex-wrap:wrap;margin:18px 0}.filters input,.filters select{padding:11px;border:1px solid #cbd8ce;border-radius:8px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:16px}.card{background:white;border-radius:14px;overflow:hidden;box-shadow:0 3px 14px #0001}.card img{width:100%;height:150px;object-fit:cover}.pad{padding:15px}.muted{color:#69776c;font-size:13px}.actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}.actions form{margin:0}.actions button{padding:8px 10px;border:0;border-radius:7px;background:#e8f3e9;cursor:pointer}
    </style></head><body><div class='wrap'><div class='top'><a href='/dashboard'>← Dashboard</a> <a href='/favorites'>My Favourites</a> <a href='/diet-plans'>Diet Plans</a></div><h1>Food & Nutrition Library</h1><p>Explore ingredients, calories and macros, save favourites, and add foods to your diary. This is the learning and tracking catalogue; order ready-to-eat meals from Cloud Kitchen.</p>
    <form class='filters'><input name='q' placeholder='Search food or ingredient' value='{{q}}'><select name='meal'><option value=''>All meals</option>{% for m in meals %}<option value='{{m}}' {% if meal==m %}selected{% endif %}>{{m.title()}}</option>{% endfor %}</select><button class='btn'>Search</button></form>
    <div class='grid'>{% for f in foods %}<article class='card'><img src='{{image(f)}}' alt='{{f.name}}'><div class='pad'><h3>{{f.icon}} {{f.name}}</h3><p class='muted'>{{f.category}} · {{f.meal.title()}}</p><b>{{f.calories}} kcal</b><p class='muted'>Protein {{f.protein}}g · Carbs {{f.carbs}}g · Fat {{f.fat}}g</p><p>{{f.ingredients}}</p><div class='actions'><form method='post' action='/favorites/toggle/{{f.id}}'><button>{{'♥ Saved' if f.id in favs else '♡ Favourite'}}</button></form><form method='post' action='/food-diary/add/{{f.id}}'><select name='meal_type'><option>Breakfast</option><option>Lunch</option><option>Snack</option><option>Dinner</option></select><button>Add to Diary</button></form></div></div></article>{% else %}<p>No matching foods found.</p>{% endfor %}</div></div></body></html>""", foods=items, q=q, meal=meal, meals=MEAL_TIMES, favs=favs, image=_fitfood_image)

@app.route("/favorites")
@login_required
def fitfood_favorites():
    user=current_user(); conn=get_db()
    rows=conn.execute("SELECT food_id FROM food_favorites WHERE user_id=? ORDER BY id DESC",(user["id"],)).fetchall()
    foods=[_fitfood_food(r["food_id"]) for r in rows]
    foods=[f for f in foods if f]
    return render_template_string("""<html><head><meta name='viewport' content='width=device-width, initial-scale=1'><title>Favourites</title><style>body{font-family:Arial;background:#f4f8f3;padding:24px}.item{background:white;padding:14px;margin:10px 0;border-radius:10px}a,button{background:#39875a;color:white;padding:9px 12px;border:0;border-radius:7px;text-decoration:none}</style></head><body><a href='/foods'>← Food Library</a><h1>My Favourite Foods</h1>{% for f in foods %}<div class='item'><b>{{f.icon}} {{f.name}}</b> — {{f.calories}} kcal<form method='post' action='/favorites/toggle/{{f.id}}'><button>Remove</button></form></div>{% else %}<p>You have not saved any foods yet.</p>{% endfor %}</body></html>""",foods=foods)

@app.route("/favorites/toggle/<int:food_id>",methods=["POST"])
@login_required
def fitfood_toggle_favorite(food_id):
    food=_fitfood_food(food_id)
    if not food: return "Food not found",404
    uid=current_user()["id"]; conn=get_db()
    row=conn.execute("SELECT id FROM food_favorites WHERE user_id=? AND food_id=?",(uid,food_id)).fetchone()
    if row: conn.execute("DELETE FROM food_favorites WHERE id=?",(row["id"],))
    else: conn.execute("INSERT OR IGNORE INTO food_favorites(user_id,food_id) VALUES(?,?)",(uid,food_id))
    conn.commit()
    return redirect(request.referrer or url_for("food_library"))

@app.route("/food-diary/add/<int:food_id>",methods=["POST"])
@login_required
def fitfood_add_diary(food_id):
    food=_fitfood_food(food_id)
    if not food: return "Food not found",404
    meal=request.form.get("meal_type","Snack")
    if meal not in ["Breakfast","Lunch","Snack","Dinner"]: meal="Snack"
    conn=get_db(); conn.execute("INSERT INTO food_diary(user_id,food_id,meal_type,log_date) VALUES(?,?,?,?)",
                                (current_user()["id"],food_id,meal,datetime.now().date().isoformat())); conn.commit()
    return redirect(url_for("fitfood_diary"))

@app.route("/food-diary")
@login_required
def fitfood_diary():
    conn=get_db(); uid=current_user()["id"]
    today=datetime.now().date().isoformat()
    rows=conn.execute("SELECT * FROM food_diary WHERE user_id=? AND log_date=? ORDER BY id DESC",(uid,today)).fetchall()
    entries=[]; totals={"calories":0,"protein":0,"carbs":0,"fat":0}
    for row in rows:
        food=_fitfood_food(row["food_id"])
        if food:
            entries.append({"food":food,"meal":row["meal_type"]})
            for k in totals: totals[k]+=food[k]
    return render_template_string("""<html><head><meta name='viewport' content='width=device-width, initial-scale=1'><title>Food Diary</title><style>body{font-family:Arial;background:#f4f8f3;padding:24px}.box{background:white;padding:16px;border-radius:12px;margin:12px 0}a{background:#39875a;color:white;padding:9px 12px;border-radius:7px;text-decoration:none}</style></head><body><a href='/dashboard'>← Dashboard</a> <a href='/foods'>Food Library</a><h1>Today's Food Diary</h1><div class='box'><b>{{totals.calories}} kcal</b> · Protein {{totals.protein}}g · Carbs {{totals.carbs}}g · Fat {{totals.fat}}g</div>{% for e in entries %}<div class='box'>{{e.food.icon}} <b>{{e.food.name}}</b> — {{e.meal}} · {{e.food.calories}} kcal</div>{% else %}<p>No food entries today. Add food from the library.</p>{% endfor %}</body></html>""",entries=entries,totals=totals)

@app.route("/diet-plans")
@login_required
def diet_plans():
    user = current_user()
    nutrition = estimate_nutrition(user)
    meal_plan = []
    labels = [("morning", "Breakfast"), ("afternoon", "Lunch"), ("evening", "Dinner")]
    for meal_key, label in labels:
        choices = recommend_foods_for_user(user, meal_key)
        if choices:
            top = choices[:min(5, len(choices))]
            best = _score_food(top[0], user)
            shortlist = [f for f in top if _score_food(f, user) >= best - 0.12]
            selected = secrets.choice(shortlist or top)
            meal_plan.append({"label": label, "food": selected})
        else:
            meal_plan.append({"label": label, "food": None})
    return render_template_string("""<!doctype html><html><head><meta name='viewport' content='width=device-width, initial-scale=1'><title>My Smart Diet Plan</title><style>
    body{font-family:Arial;background:#f4f8f3;color:#26382b;padding:24px}.wrap{max-width:900px;margin:auto}.card{background:white;padding:20px;border-radius:14px;margin:14px 0;box-shadow:0 3px 14px #0001}
    a,.btn{background:#39875a;color:white;padding:9px 12px;border-radius:7px;text-decoration:none;border:0}.muted{color:#68776c}
    .macro{display:flex;gap:12px;flex-wrap:wrap}.macro span{background:#edf6ef;padding:9px 12px;border-radius:8px}
    </style></head><body><div class='wrap'><a href='/dashboard'>← Dashboard</a>
    <h1>My Smart Diet Plan</h1><p class='muted'>Generated from your saved profile, fitness goal, food preference, allergies and available food catalogue. Update your profile to refresh these suggestions.</p>
    <div class='card'><h2>{{user.fitness_goal or 'General Fitness'}}</h2>
    <p>Your estimated daily energy target: <b>{{nutrition.target_calories}} kcal</b> · Protein target: <b>{{nutrition.protein_target}}g</b></p>
    <p class='muted'>This is a general planning estimate, not a medical prescription or guaranteed weight-change result.</p></div>
    {% for item in meal_plan %}<div class='card'><h2>{{item.label}}</h2>
      {% if item.food %}<h3>{{item.food.icon}} {{item.food.name}}</h3>
      <p>{{item.food.ingredients}}</p><div class='macro'><span>{{item.food.calories}} kcal</span><span>Protein {{item.food.protein}}g</span><span>Carbs {{item.food.carbs}}g</span><span>Fat {{item.food.fat}}g</span></div>
      {% else %}<p>No matching food is currently available for this meal and your profile restrictions.</p>{% endif %}
    </div>{% endfor %}
    <a href='/profile'>Edit Profile</a> <a href='/chatbot'>Ask Food Assistant</a></div></body></html>""",
        user=user, nutrition=nutrition, meal_plan=meal_plan)


# ============================================================
# ADMIN LOGIN, USER MONITORING AND MENU MANAGEMENT
# ============================================================
def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "admin_id" not in session:
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return wrapper


ADMIN_STYLE = """
body{font-family:Arial;background:#f4f8f3;color:#26382b;margin:0}
header{background:white;padding:16px 4%;display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap}
header h1{margin:0;color:#357a51}nav{display:flex;gap:8px;flex-wrap:wrap}
nav a,.btn{background:#39875a;color:white;padding:9px 12px;border-radius:7px;text-decoration:none;border:0;cursor:pointer}
main{max-width:1200px;margin:24px auto;padding:0 16px}
.cards{display:flex;gap:12px;flex-wrap:wrap}.card,section{background:white;padding:18px;border-radius:12px;margin-bottom:18px}
.card{flex:1;min-width:140px}.number{font-size:28px;color:#39875a;font-weight:bold}
h2{color:#357a51}table{border-collapse:collapse;width:100%;min-width:650px}
th,td{text-align:left;padding:10px;border-bottom:1px solid #e4ece4;vertical-align:top}
th{background:#eef6ef}.scroll{overflow-x:auto}
input,select,textarea{box-sizing:border-box;padding:9px;border:1px solid #ccd8ce;border-radius:7px;width:100%;margin:4px 0 10px}
label{font-size:13px;font-weight:bold}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}
.small{font-size:12px;color:#68776c}.active{color:#16804a;font-weight:bold}.offline{color:#a45a22;font-weight:bold}
img.thumb{width:64px;height:52px;object-fit:cover;border-radius:7px}.notice{padding:10px;background:#eaf6ed;border-radius:8px}
"""


def _admin_shell(title, body_html, **context):
    return render_template_string(
        """<!doctype html><html><head><title>{{title}}</title><meta name="viewport" content="width=device-width, initial-scale=1">
        <style>""" + ADMIN_STYLE + """</style></head><body><header><h1>FitFood Administration</h1><nav>
        <a href="{{url_for('admin_dashboard')}}">Dashboard</a><a href="{{url_for('admin_foods')}}">Manage Foods</a>
        <a href="{{url_for('admin_menu')}}">Kitchen Menu</a><a href="{{url_for('admin_activity')}}">User Activity</a>
        <a href="{{url_for('admin_logout')}}">Logout</a>
        </nav></header><main><h2>{{title}}</h2>""" + body_html + """</main></body></html>""",
        title=title, **context)


@app.route("/admin", methods=["GET", "POST"])
def admin_login():
    error=None
    if request.method=="POST":
        username=request.form.get("username","").strip().lower()
        password=request.form.get("password","")
        admin=get_db().execute("SELECT * FROM admins WHERE username=?",(username,)).fetchone()
        if not admin and username == "admin":
            admin=get_db().execute("SELECT * FROM admins WHERE username=?",("admin@fitfood.com",)).fetchone()
        if admin and check_password_hash(admin["password_hash"],password):
            _finish_user_session()
            session.clear()
            session["admin_id"]=admin["id"]
            return redirect(url_for("admin_dashboard"))
        error="Incorrect admin username or password."
    return render_template_string("""<!doctype html><html><head><title>FitFood Admin Login</title>
    <meta name="viewport" content="width=device-width, initial-scale=1"><style>
    *{box-sizing:border-box}body{font-family:Arial;background:#fff;color:#26382b;margin:0;min-height:100vh;display:grid;place-items:center;padding:20px}
    .wrap{display:grid;grid-template-columns:1fr 1fr;max-width:900px;width:100%;box-shadow:0 12px 50px #162b1a12;border-radius:12px;overflow:hidden}
    .art{background:#e7f0e8;padding:42px;display:flex;flex-direction:column;justify-content:center}.art h2{font-size:38px;line-height:1.1}
    .art img{width:100%;height:210px;object-fit:cover;border-radius:9px}.panel{padding:44px;background:white}
    input,button{box-sizing:border-box;width:100%;padding:12px;margin:9px 0;border-radius:7px}input{border:1px solid #ccd8ce}
    button{background:#245b45;color:white;border:0;font-weight:bold;cursor:pointer}.error{color:#b42318}.eyebrow{font-size:10px;font-weight:bold;letter-spacing:2px;color:#629276}
    a{color:#245b45;text-decoration:none;font-size:13px;font-weight:bold}@media(max-width:650px){.wrap{grid-template-columns:1fr}.art{padding:25px}.art img{height:140px}.panel{padding:28px}}
    </style></head><body><div class="wrap"><div class="art"><span class="eyebrow">FITFOOD ADMINISTRATION</span><h2>Manage better.<br>Serve healthier.</h2>
    <img src="https://images.unsplash.com/photo-1512621776951-a57141f2eefd?auto=format&fit=crop&w=900&q=85" alt="Healthy food"></div>
    <main class="panel"><h2>Admin sign in</h2><p>Access the FitFood management dashboard.</p>{% if error %}<p class="error">{{error}}</p>{% endif %}
    <form method="post"><label>Admin email</label><input name="username" type="email" required placeholder="admin@fitfood.com">
    <label>Admin password</label><input type="password" name="password" required placeholder="Enter admin password">
    <button>Sign in to admin →</button></form><p><a href="/admin/forgot-password">Forgot admin password?</a></p><a href="/">Back to User Website</a></main></div></body></html>""",error=error)


@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():
    conn=get_db()
    users=conn.execute("SELECT id,full_name,email,created_at FROM users ORDER BY id DESC").fetchall()
    orders=conn.execute("""SELECT orders.*,users.full_name FROM orders LEFT JOIN users
        ON users.id=orders.user_id ORDER BY orders.id DESC""").fetchall()
    active=conn.execute("""SELECT COUNT(DISTINCT user_id) FROM user_sessions
        WHERE logout_at IS NULL AND last_seen>=datetime('now','-10 minutes')""").fetchone()[0]
    sessions=conn.execute("""SELECT s.*,u.full_name,u.email,
        CASE WHEN s.logout_at IS NULL AND s.last_seen>=datetime('now','-10 minutes')
             THEN 'Active' ELSE 'Logged out / inactive' END AS display_status
        FROM user_sessions s JOIN users u ON u.id=s.user_id
        ORDER BY s.id DESC LIMIT 50""").fetchall()
    activity=conn.execute("""SELECT a.*,u.full_name,u.email FROM user_activity a JOIN users u
        ON u.id=a.user_id ORDER BY a.id DESC LIMIT 50""").fetchall()
    menu_count=conn.execute("SELECT COUNT(*) FROM menu_items WHERE active=1 AND COALESCE(deleted,0)=0").fetchone()[0]
    out_of_stock_count=conn.execute("SELECT COUNT(*) FROM menu_items WHERE active=1 AND COALESCE(deleted,0)=0 AND COALESCE(stock_qty,0)=0").fetchone()[0]
    package_count=conn.execute("SELECT COALESCE(SUM(stock_qty),0) FROM menu_items WHERE active=1 AND COALESCE(deleted,0)=0").fetchone()[0]
    food_count=len(FOOD_DATABASE)
    statuses=["Confirmed","Preparing","Out for Delivery","Delivered","Cancelled"]
    body="""<div class="cards">
    <div class="card">Registered users<div class="number">{{users|length}}</div></div>
    <div class="card">Active users now<div class="number">{{active}}</div><div class="small">Active within 10 minutes</div></div>
    <div class="card">Total orders<div class="number">{{orders|length}}</div></div>
    <div class="card">Kitchen items<div class="number">{{menu_count}}</div></div>
    <div class="card">Available packages<div class="number">{{package_count}}</div></div>
    <div class="card">Out of stock<div class="number">{{out_of_stock_count}}</div></div>
    <div class="card">Food library items<div class="number">{{food_count}}</div></div></div>
    <section><h2>Registered User Accounts</h2><div class="scroll"><table>
    <tr><th>ID</th><th>Name</th><th>Username / Email</th><th>Joined</th></tr>
    {% for u in users %}<tr><td>{{u.id}}</td><td>{{u.full_name}}</td><td>{{u.email}}</td><td>{{u.created_at}}</td></tr>
    {% else %}<tr><td colspan="4">No registered users.</td></tr>{% endfor %}</table></div></section>
    <section><h2>User Login Sessions</h2><p class="small">Active users have made a request in the last 10 minutes.</p><div class="scroll"><table>
    <tr><th>User</th><th>Email</th><th>Login time</th><th>Last seen</th><th>Status</th><th>IP</th></tr>
    {% for s in sessions %}<tr><td>{{s.full_name}}</td><td>{{s.email}}</td><td>{{s.login_at}}</td><td>{{s.last_seen}}</td>
    <td>{% if s.display_status == "Active" %}<span class="active">Active</span>{% else %}<span class="offline">Logged out / inactive</span>{% endif %}</td><td>{{s.ip_address}}</td></tr>
    {% else %}<tr><td colspan="6">No sessions recorded.</td></tr>{% endfor %}</table></div></section>
    <section><h2>What Users Are Doing — Recent Activity</h2><div class="scroll"><table>
    <tr><th>User</th><th>Activity</th><th>Page</th><th>Method</th><th>Time</th></tr>
    {% for a in activity %}<tr><td>{{a.full_name}}<br><span class="small">{{a.email}}</span></td><td>{{a.activity}}</td>
    <td>{{a.endpoint}}</td><td>{{a.method}}</td><td>{{a.occurred_at}}</td></tr>
    {% else %}<tr><td colspan="5">No activity recorded.</td></tr>{% endfor %}</table></div></section>
    <section><h2>Orders</h2><div class="scroll"><table><tr><th>Order</th><th>Customer</th><th>Total</th><th>Status</th><th>Update</th></tr>
    {% for o in orders %}<tr><td>{{o.order_number}}</td><td>{{o.full_name or "Unknown"}}</td><td>₹{{"%.2f"|format(o.total or 0)}}</td><td>{{o.status}}</td>
    <td><form method="post" action="{{url_for('admin_update_order',order_id=o.id)}}"><select name="status">
    {% for s in statuses %}<option value="{{s}}" {% if s==o.status %}selected{% endif %}>{{s}}</option>{% endfor %}
    </select><button class="btn">Save</button></form></td></tr>{% else %}<tr><td colspan="5">No orders.</td></tr>{% endfor %}
    </table></div></section>"""
    return _admin_shell("Admin Dashboard",body,users=users,orders=orders,active=active,
                        sessions=sessions,activity=activity,menu_count=menu_count,package_count=package_count,
                        out_of_stock_count=out_of_stock_count,food_count=food_count,statuses=statuses)


@app.route("/admin/activity")
@admin_required
def admin_activity():
    rows=get_db().execute("""SELECT a.*,u.full_name,u.email FROM user_activity a JOIN users u
        ON u.id=a.user_id ORDER BY a.id DESC LIMIT 500""").fetchall()
    body="""<section><p>Latest 500 user page visits and actions.</p><div class="scroll"><table>
    <tr><th>User</th><th>Action</th><th>Page</th><th>Method</th><th>HTTP</th><th>Time</th></tr>
    {% for a in rows %}<tr><td>{{a.full_name}}<br><span class="small">{{a.email}}</span></td><td>{{a.activity}}</td>
    <td>{{a.endpoint}}</td><td>{{a.method}}</td><td>{{a.status_code}}</td><td>{{a.occurred_at}}</td></tr>
    {% else %}<tr><td colspan="6">No activity.</td></tr>{% endfor %}</table></div></section>"""
    return _admin_shell("User Activity Log",body,rows=rows)


@app.route("/admin/menu",methods=["GET","POST"])
@admin_required
def admin_menu():
    error=None
    if request.method=="POST":
        f=request.form
        name=(f.get("name") or "").strip()
        category=(f.get("category") or "Fruits").strip()
        image=(f.get("image_url") or "").strip()
        try:
            price=float(f.get("price") or 0); calories=int(f.get("calories") or 0)
            protein=int(f.get("protein") or 0); prep=int(f.get("prep_time_min") or 5)
        except ValueError:
            price=-1; calories=protein=0; prep=5
        if not name or not category or price<0:
            error="Enter item name, category and a valid price."
        elif image and not image.startswith(("https://","http://")):
            error="Image URL must begin with http:// or https://."
        else:
            try: stock_qty=max(0,int(f.get("stock_qty") or 0))
            except ValueError: stock_qty=0
            if not image:
                image = _cloud_kitchen_image(name)
            conn=get_db()
            conn.execute("""INSERT INTO menu_items(name,category,description,price,image_url,calories,
                protein,veg,vegan,icon,tags_json,prep_time_min,ingredients,active,deleted,stock_qty)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,1,0,?)""",
                (name,category,(f.get("description") or "").strip(),price,image,calories,protein,
                 1 if f.get("veg")=="on" else 0,1 if f.get("vegan")=="on" else 0,
                 "🍎" if category.lower() in ("fruit","fruits") else "🍽️",
                 json.dumps(["Freshly added"]),prep,(f.get("ingredients") or "").strip(),stock_qty))
            conn.commit()
            return redirect(url_for("admin_menu"))
    items=get_db().execute("SELECT * FROM menu_items ORDER BY deleted ASC,active DESC,category,name").fetchall()
    body="""{% if error %}<p class="notice">{{error}}</p>{% endif %}
    <section><h2>Add a Fruit or Food Item</h2><form method="post"><div class="grid">
    <div><label>Item name</label><input name="name" required placeholder="Fresh apple"></div>
    <div><label>Category</label><select name="category"><option>Fruits</option><option>Breakfast</option><option>Lunch</option>
    <option>Dinner</option><option>Snacks</option><option>Salads</option><option>Beverages</option></select></div>
    <div><label>Price (₹)</label><input name="price" type="number" min="0" step=".01" required></div>
    <div><label>Calories</label><input name="calories" type="number" min="0" value="0"></div>
    <div><label>Protein (g)</label><input name="protein" type="number" min="0" value="0"></div>
    <div><label>Available packages</label><input name="stock_qty" type="number" min="0" value="20"></div>
    <div><label>Prep time (minutes)</label><input name="prep_time_min" type="number" min="0" value="5"></div></div>
    <label>Description</label><textarea name="description"></textarea><label>Ingredients</label><textarea name="ingredients"></textarea>
    <label>Real image URL (optional)</label><input name="image_url" type="url" placeholder="https://...">
    <label><input type="checkbox" name="veg" checked style="width:auto"> Vegetarian</label>
    <label><input type="checkbox" name="vegan" style="width:auto"> Vegan</label><br><button class="btn">Add Item</button></form></section>
    <section><h2>Menu Items and Prices</h2><div class="scroll"><table><tr><th>Photo</th><th>Item</th><th>Category</th><th>Price</th><th>Packages</th><th>Availability</th><th>Actions</th></tr>
    {% for i in items %}<tr><td><img class="thumb" src="{{i.image_url}}" alt="{{i.name}}"></td><td>{{i.name}}</td><td>{{i.category}}</td>
    <td>₹{{"%.2f"|format(i.price)}}</td><td><form method="post" action="{{url_for('admin_menu_stock',item_id=i.id)}}"><input style="width:75px" type="number" min="0" name="stock_qty" value="{{i.stock_qty or 0}}"><button class="btn">Save</button></form></td>
    <td>{% if i.deleted %}Deleted{% elif i.stock_qty|int <= 0 %}Out of stock{% elif i.active %}Available{% else %}Hidden{% endif %}</td>
    <td><form method="post" action="{{url_for('admin_menu_toggle',item_id=i.id)}}"><button class="btn">{{"Hide" if i.active else "Restore"}}</button></form>
    <form method="post" action="{{url_for('admin_menu_stockout',item_id=i.id)}}"><button class="btn">{{"Mark Out of Stock" if i.stock_qty|int > 0 else "Mark In Stock"}}</button></form>
    <form method="post" action="{{url_for('admin_menu_delete',item_id=i.id)}}" onsubmit="return confirm('Delete this item? You can restore it later.')"><button class="btn">{{"Restore Item" if i.deleted else "Delete"}}</button></form></td></tr>
    {% else %}<tr><td colspan="7">No menu items.</td></tr>{% endfor %}</table></div></section>"""
    return _admin_shell("Menu and Price Management",body,items=items,error=error)


@app.route("/admin/menu/<int:item_id>/price",methods=["POST"])
@admin_required
def admin_menu_price(item_id):
    try:
        price=float(request.form.get("price",""))
        if price<0: raise ValueError
    except ValueError:
        return "Enter a valid non-negative price.",400
    conn=get_db()
    cur=conn.execute("UPDATE menu_items SET price=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",(price,item_id))
    conn.commit()
    if not cur.rowcount: return "Menu item not found.",404
    return redirect(url_for("admin_menu"))


@app.route("/admin/menu/<int:item_id>/toggle",methods=["POST"])
@admin_required
def admin_menu_toggle(item_id):
    conn=get_db()
    conn.execute("UPDATE menu_items SET active=CASE WHEN active=1 THEN 0 ELSE 1 END,"
                 "updated_at=CURRENT_TIMESTAMP WHERE id=? AND COALESCE(deleted,0)=0",(item_id,))
    conn.commit()
    return redirect(url_for("admin_menu"))


@app.route("/admin/menu/<int:item_id>/stock", methods=["POST"])
@admin_required
def admin_menu_stock(item_id):
    try: qty=max(0,int(request.form.get("stock_qty") or 0))
    except ValueError: return "Enter a valid package quantity.",400
    conn=get_db(); cur=conn.execute("UPDATE menu_items SET stock_qty=?,active=1,updated_at=CURRENT_TIMESTAMP WHERE id=? AND COALESCE(deleted,0)=0",(qty,item_id)); conn.commit()
    if not cur.rowcount: return "Menu item not found.",404
    return redirect(url_for("admin_menu"))

@app.route("/admin/menu/<int:item_id>/stockout", methods=["POST"])
@admin_required
def admin_menu_stockout(item_id):
    conn=get_db(); row=conn.execute("SELECT stock_qty FROM menu_items WHERE id=?",(item_id,)).fetchone()
    if not row: return "Menu item not found.",404
    qty=0 if int(row["stock_qty"] or 0)>0 else 20
    conn.execute("UPDATE menu_items SET stock_qty=?,active=1,updated_at=CURRENT_TIMESTAMP WHERE id=? AND COALESCE(deleted,0)=0",(qty,item_id)); conn.commit()
    return redirect(url_for("admin_menu"))

@app.route("/admin/menu/<int:item_id>/delete", methods=["POST"])
@admin_required
def admin_menu_delete(item_id):
    conn=get_db(); row=conn.execute("SELECT deleted FROM menu_items WHERE id=?",(item_id,)).fetchone()
    if not row: return "Menu item not found.",404
    deleted=0 if int(row["deleted"] or 0) else 1
    conn.execute("UPDATE menu_items SET deleted=?,active=CASE WHEN ?=1 THEN 0 ELSE 1 END,updated_at=CURRENT_TIMESTAMP WHERE id=?",(deleted,deleted,item_id)); conn.commit()
    return redirect(url_for("admin_menu"))

@app.route("/admin/order/<int:order_id>/status",methods=["POST"])
@admin_required
def admin_update_order(order_id):
    allowed={"Confirmed","Preparing","Out for Delivery","Delivered","Cancelled"}
    status=request.form.get("status","")
    if status not in allowed: return "Invalid order status",400
    conn=get_db()
    cur=conn.execute("UPDATE orders SET status=? WHERE id=?",(status,order_id))
    if not cur.rowcount:
        conn.rollback()
        return "Order not found",404
    conn.execute("INSERT INTO order_status_history (order_id,status,changed_by) VALUES (?,?,?)",
                 (order_id,status,"admin"))
    conn.commit()
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/logout")
def admin_logout():
    session.pop("admin_id",None)
    return redirect(url_for("admin_login"))


# ============================================================
# ADMIN FOOD CATALOGUE — SHARED WITH USER LIBRARY + AI ASSISTANT
# ============================================================
def load_custom_foods():
    """Load administrator-created foods into the same catalogue used by users and AI."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM custom_foods WHERE active=1 ORDER BY id").fetchall()
    conn.close()
    # Remove previously loaded custom entries before refreshing (use IDs >= 100000).
    FOOD_DATABASE[:] = [f for f in FOOD_DATABASE if int(f.get("id", 0)) < 100000]
    for row in rows:
        FOOD_DATABASE.append({
            "id": 100000 + int(row["id"]), "name": row["name"], "meal": row["meal"],
            "category": row["category"], "calories": int(row["calories"] or 0),
            "protein": float(row["protein"] or 0), "carbs": float(row["carbs"] or 0),
            "fat": float(row["fat"] or 0), "ingredients": row["ingredients"] or "",
            "veg": bool(row["veg"]), "vegan": bool(row["vegan"]),
            "allergens": _csv_to_list(row["allergens"] or ""),
            "goals": _csv_to_list(row["goals"] or "General Fitness"),
            "icon": "🥗", "image_url": row["image_url"] or ""
        })


@app.route("/admin/foods", methods=["GET", "POST"])
@admin_required
def admin_foods():
    error = None
    if request.method == "POST":
        f = request.form
        name = (f.get("name") or "").strip()
        meal = (f.get("meal") or "morning").strip().lower()
        category = (f.get("category") or "Healthy Meal").strip()
        image = (f.get("image_url") or "").strip()
        try:
            calories = int(f.get("calories") or 0)
            protein = float(f.get("protein") or 0)
            carbs = float(f.get("carbs") or 0)
            fat = float(f.get("fat") or 0)
        except ValueError:
            calories, protein, carbs, fat = -1, -1, -1, -1
        if not name or meal not in MEAL_TIMES or min(calories, protein, carbs, fat) < 0:
            error = "Enter a food name, valid meal time and non-negative nutrition values."
        elif image and not image.startswith(("https://", "http://")):
            error = "Food image must be a valid http:// or https:// URL."
        else:
            conn = get_db()
            conn.execute("""INSERT INTO custom_foods
                (name,meal,category,calories,protein,carbs,fat,ingredients,image_url,veg,vegan,allergens,goals)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (name, meal, category, calories, protein, carbs, fat,
                 (f.get("ingredients") or "").strip(), image,
                 1 if f.get("veg") == "on" else 0, 1 if f.get("vegan") == "on" else 0,
                 (f.get("allergens") or "").strip(), (f.get("goals") or "General Fitness").strip()))
            conn.commit()
            load_custom_foods()
            return redirect(url_for("admin_foods"))
    rows = get_db().execute("SELECT * FROM custom_foods ORDER BY id DESC").fetchall()
    body = """{% if error %}<p class='notice'>{{error}}</p>{% endif %}
    <section><h2>Add Food to the Shared Catalogue</h2>
    <p class='small'>Foods added here immediately appear in the user's food library and can be selected by the AI food recommendation assistant.</p>
    <form method='post'><div class='grid'>
      <div><label>Food name</label><input name='name' required></div>
      <div><label>Meal time</label><select name='meal'><option value='morning'>Morning</option><option value='afternoon'>Afternoon</option><option value='evening'>Evening</option><option value='night'>Night</option></select></div>
      <div><label>Category</label><input name='category' value='Healthy Meal' required></div>
      <div><label>Calories (kcal)</label><input name='calories' type='number' min='0' value='250' required></div>
      <div><label>Protein (g)</label><input name='protein' type='number' min='0' step='.1' value='10'></div>
      <div><label>Carbs (g)</label><input name='carbs' type='number' min='0' step='.1' value='30'></div>
      <div><label>Fat (g)</label><input name='fat' type='number' min='0' step='.1' value='8'></div>
    </div><label>Ingredients</label><textarea name='ingredients'></textarea>
    <label>Real food image URL</label><input name='image_url' type='url' placeholder='https://images.unsplash.com/...'>
    <label>Allergens (comma separated)</label><input name='allergens' placeholder='dairy, nuts, gluten'>
    <label>Suitable goals (comma separated)</label><input name='goals' value='Weight Loss, Muscle Building, Maintain Weight, General Fitness'>
    <label><input type='checkbox' name='veg' checked style='width:auto'> Vegetarian</label>
    <label><input type='checkbox' name='vegan' style='width:auto'> Vegan</label><br><button class='btn'>Add to Food Library</button></form></section>
    <section><h2>Administrator-added Foods</h2><div class='scroll'><table><tr><th>Food</th><th>Meal</th><th>Nutrition</th><th>Image</th><th>Action</th></tr>
    {% for f in rows %}<tr><td><b>{{f.name}}</b><br>{{f.category}}</td><td>{{f.meal}}</td><td>{{f.calories}} kcal · P {{f.protein}}g · C {{f.carbs}}g · F {{f.fat}}g</td><td>{% if f.image_url %}<img class='thumb' src='{{f.image_url}}'>{% else %}Default real food photo{% endif %}</td><td><form method='post' action='{{url_for("admin_food_delete",food_id=f.id)}}' onsubmit='return confirm("Delete this food from the shared catalogue?")'><button class='btn'>Delete</button></form></td></tr>
    {% else %}<tr><td colspan='5'>No custom foods added yet.</td></tr>{% endfor %}</table></div></section>"""
    return _admin_shell("Food Catalogue Management", body, rows=rows, error=error)


@app.route("/admin/foods/<int:food_id>/delete", methods=["POST"])
@admin_required
def admin_food_delete(food_id):
    conn = get_db()
    conn.execute("UPDATE custom_foods SET active=0 WHERE id=?", (food_id,))
    conn.commit()
    load_custom_foods()
    return redirect(url_for("admin_foods"))


# ============================================================
# MAIN
# ============================================================
if __name__ == "__main__":
    init_db()
    load_custom_foods()
    print("=" * 60)
    print("  🌿 FitFood  —  Food · Exercise · Cloud Kitchen")
    print("=" * 60)
    print(f"  DB  : {DB_PATH}")
    print("  Orders: saved to this same SQLite database; back it up before replacing the project folder.")
    print(f"  Run : http://{HOST}:{PORT}")
    print(f"  Demo User: user@fitfood.com / User@123\n  Admin: admin@fitfood.com / Admin@123")
    print("=" * 60)
    app.run(host=HOST, port=PORT, debug=False)