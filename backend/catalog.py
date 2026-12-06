"""Static exercise catalog: the single source of truth for exercise content.

Pure data: no Streamlit, no database. Used by backend/seed.py to fill the
exercises / level_targets tables and by frontend/exercises.py to draw pages.
"""

from config import SUPPORT_EMAIL

LEVELS = ["Beginner", "Intermediate", "Advanced"]


# kind: "reps" -> targets are a repetition count; "hold" -> targets are seconds.
# per_leg: for alternating-leg exercises, also show the per-leg split.
EXERCISES = {
    "push_ups": {
        "name": "Push-Up",
        "kind": "reps",
        "unit": "push-ups",
        "tutorial_url": "https://www.youtube.com/watch?v=EjEiZZ4VNrE",
        "description": "Track your push-ups in real-time. Perform the push-ups in front of your webcam, "
                       "and let the AI track your posture, count, and form live!",
        "tips": [
            "Maintain a Straight Line: Keep your body in a straight line from your head to your heels throughout the movement.",
            "Hand Placement: Position your hands slightly wider than shoulder-width apart.",
            "Elbow Position: Lower your body while keeping your elbows at a 45-degree angle to your body to avoid strain on the shoulders.",
            "Engage Your Core: Tighten your core to maintain stability and prevent sagging in your lower back.",
            "Controlled Movement: Perform the movement in a controlled manner, avoiding rapid movements that can strain your muscles or lead to improper form.",
        ],
        "camera_steps": [
            "Face forward to the camera.",
            "Align your body and ensure the camera can capture your full range of motion.",
            "Start the virtual coach to begin tracking your form and count.",
            "Make sure your posture is correct and the camera captures your push-up movement clearly.",
        ],
        "targets": {"Beginner": (5, 10), "Intermediate": (15, 20), "Advanced": (25, 30)},
    },
    "forward_lunges": {
        "name": "Forward Lunges",
        "kind": "reps",
        "unit": "lunges",
        "per_leg": True,
        "tutorial_url": "https://www.youtube.com/watch?v=COKYKgQ8KR0",
        "description": "Track your Forward Lunges in real time. Perform lunges in front of your webcam, "
                       "and let the AI count your reps and analyze your form live!",
        "tips": [
            "Proper Step: Step forward with a long stride, ensuring that your back knee nearly touches the ground while your front knee stays over your ankle (not extending beyond your toes).",
            "Chest Up: Keep your chest lifted and shoulders back to maintain a strong, upright posture.",
            "Engage Your Core: Tighten your core to maintain balance and stability throughout the movement.",
            "Push from Your Heel: Push back up through the heel of your front foot to return to the standing position.",
            "Controlled Movement: Perform the lunge with controlled movement—don’t rush through the exercise.",
        ],
        "camera_steps": [
            "Stand tall with your feet hip-width apart.",
            "Ensure your camera captures your full body and the lunge motion.",
            "Start the virtual coach to begin tracking your lunges.",
            "Maintain proper form and steady movement as you step forward and lower your body into a lunge.",
        ],
        "targets": {"Beginner": (10, 15), "Intermediate": (20, 30), "Advanced": (40, 50)},
    },
    "reverse_lunges": {
        "name": "Reverse Lunges",
        "kind": "reps",
        "unit": "lunges",
        "per_leg": True,
        # Found via web search ("Reverse Lunge Form for Beginners (Step-by-Step)").
        # TODO: watch it once to confirm you're happy with it as the official tutorial.
        "tutorial_url": "https://www.youtube.com/watch?v=ALl174GTuoY",
        "description": "Track your Reverse Lunges in real time. Perform lunges in front of your webcam, "
                       "and let the AI count your reps and analyze your form live!",
        "tips": [
            "Proper Step: Step back with a long stride, ensuring that your front knee stays over your ankle (not extending beyond your toes) while your back knee nearly touches the ground.",
            "Chest Up: Keep your chest lifted and shoulders back to maintain a strong, upright posture.",
            "Engage Your Core: Tighten your core to maintain balance and stability throughout the movement.",
            "Push from Your Heel: Push back up through the heel of your front foot to return to the standing position.",
            "Controlled Movement: Perform the lunge with controlled movement—don’t rush through the exercise.",
        ],
        "camera_steps": [
            "Stand tall with your feet hip-width apart.",
            "Ensure your camera captures your full body and the reverse lunge motion.",
            "Start the virtual coach to begin tracking your lunges.",
            "Maintain proper form and steady movement as you step backward into a lunge.",
        ],
        "targets": {"Beginner": (10, 15), "Intermediate": (20, 30), "Advanced": (40, 50)},
    },
    "full_plank": {
        "name": "Full Plank",
        "kind": "hold",
        "tutorial_url": "https://www.youtube.com/watch?v=pSHjTRCQxIw",
        "description": "Track your Full Plank posture in real-time. Perform the plank in front of your webcam, "
                       "and let the AI track your posture, duration, and form live!",
        "tips": [
            "Maintain a Straight Line: Keep your body in a straight line from your head to your heels, avoiding sagging or piking.",
            "Core Engagement: Tighten your core to maintain balance and avoid arching your back.",
            "Hand and Elbow Placement: Ensure your elbows are directly under your shoulders and your hands are flat on the ground.",
            "Neck Alignment: Keep your neck neutral and avoid looking up or letting your head drop.",
            "Breathe: Focus on deep, controlled breaths to avoid strain and help you hold the position longer.",
        ],
        "camera_steps": [
            "Ensure your body is in a straight line from head to heels.",
            "Align the camera to capture the entire body to monitor your form effectively.",
            "Start the virtual coach to begin tracking your form and timing.",
            "Make sure your posture is correct and the camera captures your full plank movement clearly.",
        ],
        "targets": {"Beginner": (20, 30), "Intermediate": (45, 60), "Advanced": (60, 120)},
    },
    "elbow_plank": {
        "name": "Elbow Plank",
        "kind": "hold",
        "tutorial_url": "https://www.youtube.com/watch?v=ASdvN_XEl_c",
        "description": "Track your Elbow Plank posture in real-time. Perform the plank in front of your webcam, "
                       "and let the AI track your posture, duration, and form live!",
        "tips": [
            "Maintain a Straight Line: Keep your body in a straight line from your head to your heels.",
            "Elbow Position: Position your elbows directly beneath your shoulders to ensure proper alignment.",
            "Core Engagement: Tighten your core to prevent your back from sagging and to maintain stability.",
            "Leg Position: Keep your legs straight and together to engage your core and lower body effectively.",
            "Breathe: Keep a steady breathing pattern to avoid unnecessary strain and discomfort.",
        ],
        "camera_steps": [
            "Ensure your body is in a straight line from head to heels.",
            "Position the camera to capture your form effectively, ensuring your elbows are directly beneath your shoulders.",
            "Start the virtual coach to begin tracking your form and timing.",
            "Make sure your posture is correct and the camera captures your full elbow plank movement clearly.",
        ],
        "targets": {"Beginner": (20, 30), "Intermediate": (45, 60), "Advanced": (60, 120)},
    },
}


def youtube_thumbnail(url: str) -> str:
    """hqdefault thumbnail for a https://www.youtube.com/watch?v=<id> URL."""
    video_id = url.split("v=", 1)[1].split("&", 1)[0]
    return f"https://img.youtube.com/vi/{video_id}/hqdefault.jpg"


# Blogs, videos and meal ideas for the Blogs page. Every link was checked to exist
# with a matching title (Dec 2026). No view counts: views_label is left empty.
# The seed removes any resource whose title is no longer in this list.
RESOURCES = [
    # --- articles ---
    {"kind": "blog", "title": "Push-Ups: exercise guide", "author": "American Council on Exercise (ACE)",
     "url": "https://www.acefitness.org/resources/everyone/exercise-library/41/push-up/",
     "description": "Step-by-step push-up technique with photos, plus easier and harder variations."},
    {"kind": "blog", "title": "Forward Lunge: exercise guide", "author": "American Council on Exercise (ACE)",
     "url": "https://www.acefitness.org/resources/everyone/exercise-library/94/forward-lunge/",
     "description": "How to lunge with control: drop the hips straight down and keep the front knee steady."},
    {"kind": "blog", "title": "How To Do a Plank", "author": "American Council on Exercise (ACE)",
     "url": "https://www.acefitness.org/resources/everyone/exercise-library/32/front-plank/",
     "description": "Front plank set-up, breathing and the common mistakes to avoid."},
    {"kind": "blog", "title": "Try this move for better core strength", "author": "Harvard Health Publishing",
     "url": "https://www.harvardhealth.org/healthy-aging-and-longevity/try-this-move-for-better-core-strength",
     "description": "Why the plank beats sit-ups for your core, and how to build up your hold time safely."},
    {"kind": "blog", "title": "Core exercises: Why you should strengthen your core muscles", "author": "Mayo Clinic",
     "url": "https://www.mayoclinic.org/healthy-lifestyle/fitness/in-depth/core-exercises/art-20044751",
     "description": "How a strong core helps balance, posture and everyday movement."},
    {"kind": "blog", "title": "Why posture matters", "author": "Harvard Health Publishing",
     "url": "https://www.harvardhealth.org/healthy-aging-and-longevity/why-good-posture-matters",
     "description": "How poor posture affects strength, balance and back and neck pain."},
    {"kind": "blog", "title": "In a slump? Fix your posture", "author": "Harvard Health Publishing",
     "url": "https://www.harvardhealth.org/healthy-aging-and-longevity/in-a-slump-fix-your-posture",
     "description": "Simple habits and exercises that help you sit and stand taller."},
    {"kind": "blog", "title": "How to improve your strength and flexibility", "author": "NHS",
     "url": "https://www.nhs.uk/live-well/exercise/how-to-improve-strength-flexibility/",
     "description": "The NHS guide to muscle-strengthening and flexibility exercises you can do at home."},
    {"kind": "blog", "title": "Physical activity guidelines for adults aged 19 to 64", "author": "NHS",
     "url": "https://www.nhs.uk/live-well/exercise/physical-activity-guidelines-for-adults-aged-19-to-64/",
     "description": "How much activity adults need each week, including strength work on 2 days."},
    {"kind": "blog", "title": "Eating and exercise: 5 tips to maximize your workouts", "author": "Mayo Clinic",
     "url": "https://www.mayoclinic.org/healthy-lifestyle/fitness/in-depth/art-20045506",
     "description": "What and when to eat before and after a workout, and how to stay hydrated."},
    {"kind": "blog", "title": "Healthy Eating Plate", "author": "Harvard T.H. Chan School of Public Health",
     "url": "https://nutritionsource.hsph.harvard.edu/healthy-eating-plate/",
     "description": "A simple guide to building balanced meals: half vegetables and fruit, whole grains and healthy protein."},
    # --- videos ---
    {"kind": "video", "title": "The Perfect Push Up | Do it right!", "author": "Calisthenicmovement",
     "url": "https://www.youtube.com/watch?v=IODxDxX7oi4"},
    {"kind": "video", "title": "How to Do a Lunge", "author": "Howcast",
     "url": "https://www.youtube.com/watch?v=COKYKgQ8KR0"},
    {"kind": "video", "title": "How to Do a Proper Plank", "author": "LivestrongWoman",
     "url": "https://www.youtube.com/watch?v=B296mZDhrP4"},
    {"kind": "video", "title": "The PERFECT 10 Minute Daily Posture Routine", "author": "Jeremy Ethier",
     "url": "https://www.youtube.com/watch?v=RqcOCBb4arc"},
    {"kind": "video", "title": "The benefits of good posture", "author": "TED-Ed",
     "url": "https://www.youtube.com/watch?v=OyK0oE5rwFY"},
    {"kind": "video", "title": "10 Minute Morning Stretch for every day", "author": "Mady Morrison",
     "url": "https://www.youtube.com/watch?v=ihba9Lw0tv4"},
    # --- healthy meal ideas (recipes) ---
    {"kind": "meal", "title": "Tarka dhal", "author": "BBC Good Food",
     "url": "https://www.bbcgoodfood.com/recipes/tarka-dhal",
     "description": "Comforting lentil dhal: plant protein and fibre. Great with rice or roti after a workout."},
    {"kind": "meal", "title": "Chana masala", "author": "BBC Good Food",
     "url": "https://www.bbcgoodfood.com/recipes/chana-masala",
     "description": "Spiced chickpea curry, high in protein and fibre. Batch-cook it for the week."},
    {"kind": "meal", "title": "Chicken tikka skewers", "author": "BBC Good Food",
     "url": "https://www.bbcgoodfood.com/recipes/chicken-tikka-skewers",
     "description": "Yoghurt-marinated grilled chicken: a lean, high-protein post-workout meal."},
    {"kind": "meal", "title": "Kitchuri (khichdi)", "author": "BBC Good Food",
     "url": "https://www.bbcgoodfood.com/recipes/khichdi",
     "description": "Rice and lentils cooked together: easy to digest, with carbs and protein to refuel."},
    {"kind": "meal", "title": "Overnight oats", "author": "BBC Good Food",
     "url": "https://www.bbcgoodfood.com/recipes/overnight-oats",
     "description": "A make-ahead breakfast with slow-release carbs. Add fruit and yoghurt for protein."},
]
for _r in RESOURCES:
    _r.setdefault("description", None)
    _r.setdefault("views_label", None)
    if "youtube.com/watch" in _r["url"]:
        _r.setdefault("thumbnail_url", youtube_thumbnail(_r["url"]))
    else:
        _r.setdefault("thumbnail_url", None)

# Copied from frontend/CommunitySupport.py, in display order.
FAQS = [
    ("What is TrackiT?",
     "TrackiT is an AI-powered fitness coach: it counts your reps and checks your form through your webcam, "
     "watches your sitting posture, tracks your progress, and answers questions in the coach chat."),
    ("How do I join TrackiT?",
     "Open the Account page from the sidebar and choose the Sign up tab. It takes less than a minute, "
     "and you can start on the free plan right away."),
    ("Is TrackiT free to use?",
     "TrackiT offers both free and premium plans, with the premium plan offering advanced features and tailored guidance."),
    ("Can I change my level?",
     "Yes. Pick Beginner, Intermediate or Advanced on any exercise page before you start; the targets change with it."),
    ("What equipment do I need to use TrackiT?",
     "None. Every TrackiT exercise uses your body weight. You need a little floor space and, for the "
     "Virtual Coach and Posture Fixer, a webcam."),
    ("Does TrackiT work offline?",
     "No. TrackiT runs in your browser and needs an internet connection. The camera video is analysed "
     "live and is never saved."),
    ("How do I contact customer support?",
     "Premium members can book a free 30-minute call with a coach on the Virtual Meetings page. "
     f"Everyone can also email us at {SUPPORT_EMAIL}."),
]
