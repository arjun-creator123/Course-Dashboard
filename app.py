from flask import Flask, request, jsonify
from flask_cors import CORS
import json
import os
import datetime

# -----------------------------
# Configuration & helpers
# -----------------------------

DATA_FILE = "courses.json"
VALID_STATUSES = {"Not Started", "In Progress", "Completed"}

app = Flask(__name__)
CORS(app)
def ensure_data_file():
    """Ensure the storage file exists. If not, create it as an empty list []."""
    if not os.path.exists(DATA_FILE):
        try:
            os.makedirs(os.path.dirname(DATA_FILE) or ".", exist_ok=True)
            with open(DATA_FILE, "w", encoding="utf-8") as f:
                json.dump([], f, indent=2)
        except Exception as e:
            # In a real app you might log this
            print(f"Error creating data file: {e}")

def load_courses():
    """Load the list of courses from the JSON file. Returns a list."""
    try:
        if not os.path.exists(DATA_FILE):
            return []
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                return data
            # If the file is corrupted or not a list, reset to empty
            return []
    except json.JSONDecodeError:
        # Malformed JSON; treat as empty storage
        return []
    except Exception as e:
        # File I/O error
        raise

def save_courses(courses):
    """Persist the list of courses to the JSON file."""
    try:
        # Ensure directory exists (in case someone moves the file)
        os.makedirs(os.path.dirname(DATA_FILE) or ".", exist_ok=True)
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(courses, f, indent=2)
    except Exception as e:
        # Propagate to caller for proper HTTP 500 handling
        raise

def get_next_id(courses):
    """Compute the next auto-incremented id starting from 1."""
    if not courses:
        return 1
    max_id = max((course.get("id", 0) for course in courses))
    try:
        return int(max_id) + 1
    except Exception:
        return 1

def find_course_by_id(courses, course_id):
    """Find and return a course by id, or None if not found."""
    for c in courses:
        if c.get("id") == course_id:
            return c
    return None

def is_valid_date(date_str):
    """Validate date string is in YYYY-MM-DD format."""
    try:
        datetime.datetime.strptime(date_str, "%Y-%m-%d")
        return True
    except Exception:
        return False

def is_valid_status(status):
    """Validate status is one of the allowed values."""
    return status in VALID_STATUSES

# -----------------------------
# Initialize storage
# -----------------------------
ensure_data_file()

# -----------------------------
# API Endpoints
# -----------------------------


# 1) Create a new course
# POST /api/courses
@app.route("/api/courses", methods=["POST"])
def create_course():
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"error": "Request must be JSON"}), 400

    # Required fields
    required = ["name", "description", "target_date", "status"]
    missing = [field for field in required if field not in data or not str(data[field]).strip()]
    if missing:
        return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400

    if not is_valid_date(str(data["target_date"])):
        return jsonify({"error": "Invalid target_date format. Use YYYY-MM-DD."}), 400

    if not is_valid_status(str(data["status"])):
        return jsonify({"error": "Invalid status. Must be one of: Not Started, In Progress, Completed."}), 400

    try:
        courses = load_courses()
        new_id = get_next_id(courses)
        new_course = {
            "id": new_id,
            "name": str(data["name"]),
            "description": str(data["description"]),
            "target_date": str(data["target_date"]),
            "status": str(data["status"]),
            "created_at": datetime.datetime.utcnow().isoformat() + "Z"
        }
        courses.append(new_course)
        save_courses(courses)
        return jsonify(new_course), 201
    except Exception as e:
        # File I/O or unexpected error
        return jsonify({"error": f"Failed to write to storage: {str(e)}"}), 500

# 2) Get all courses
# GET /api/courses
@app.route("/api/courses", methods=["GET"])
def get_all_courses():
    try:
        courses = load_courses()
        return jsonify(courses), 200
    except Exception as e:
        return jsonify({"error": f"Failed to read storage: {str(e)}"}), 500

# 3) Get a specific course by id
# GET /api/courses/<id>
@app.route("/api/courses/<int:course_id>", methods=["GET"])
def get_course(course_id):
    try:
        courses = load_courses()
        course = find_course_by_id(courses, course_id)
        if not course:
            return jsonify({"error": "Course not found"}), 404
        return jsonify(course), 200
    except Exception as e:
        return jsonify({"error": f"Failed to read storage: {str(e)}"}), 500

# 4) Update a course by id in path
# PUT /api/courses/<id>  OR  PATCH /api/courses/<id>
@app.route("/api/courses/<int:course_id>", methods=["PUT", "PATCH"])
def update_course_path(course_id):
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"error": "No data provided for update"}), 400

    try:
        courses = load_courses()
        course = find_course_by_id(courses, course_id)
        if not course:
            return jsonify({"error": "Course not found"}), 404

        # Update allowed fields if provided
        if "name" in data:
            if not str(data["name"]).strip():
                return jsonify({"error": "name cannot be empty"}), 400
            course["name"] = str(data["name"])
        if "description" in data:
            if not str(data["description"]).strip():
                return jsonify({"error": "description cannot be empty"}), 400
            course["description"] = str(data["description"])
        if "target_date" in data:
            if not is_valid_date(str(data["target_date"])):
                return jsonify({"error": "Invalid target_date format. Use YYYY-MM-DD."}), 400
            course["target_date"] = str(data["target_date"])
        if "status" in data:
            if not is_valid_status(str(data["status"])):
                return jsonify({"error": "Invalid status. Must be one of: Not Started, In Progress, Completed."}), 400
            course["status"] = str(data["status"])

        save_courses(courses)
        return jsonify(course), 200
    except Exception as e:
        return jsonify({"error": f"Failed to update storage: {str(e)}"}), 500

# 5) Update a course by id in body (PUT /api/courses with id in payload)
# This satisfies the requirement to support PUT /api/courses (update by payload)
@app.route("/api/courses", methods=["PUT"])
def update_course_by_body():
    data = request.get_json(silent=True)
    if not data or "id" not in data:
        return jsonify({"error": "Missing id in request body for update"}), 400

    try:
        course_id = int(data["id"])
    except Exception:
        return jsonify({"error": "Invalid id in request body"}), 400

    try:
        courses = load_courses()
        course = find_course_by_id(courses, course_id)
        if not course:
            return jsonify({"error": "Course not found"}), 404

        updated = False

        if "name" in data:
            if not str(data["name"]).strip():
                return jsonify({"error": "name cannot be empty"}), 400
            course["name"] = str(data["name"])
            updated = True
        if "description" in data:
            if not str(data["description"]).strip():
                return jsonify({"error": "description cannot be empty"}), 400
            course["description"] = str(data["description"])
            updated = True
        if "target_date" in data:
            if not is_valid_date(str(data["target_date"])):
                return jsonify({"error": "Invalid target_date format. Use YYYY-MM-DD."}), 400
            course["target_date"] = str(data["target_date"])
            updated = True
        if "status" in data:
            if not is_valid_status(str(data["status"])):
                return jsonify({"error": "Invalid status. Must be one of: Not Started, In Progress, Completed."}), 400
            course["status"] = str(data["status"])
            updated = True

        if not updated:
            return jsonify({"error": "No valid fields provided to update"}), 400

        save_courses(courses)
        return jsonify(course), 200
    except Exception as e:
        return jsonify({"error": f"Failed to update storage: {str(e)}"}), 500

# 6) Delete a course by id in path
# DELETE /api/courses/<id>
@app.route("/api/courses/<int:course_id>", methods=["DELETE"])
def delete_course_by_path(course_id):
    try:
        courses = load_courses()
        course = find_course_by_id(courses, course_id)
        if not course:
            return jsonify({"error": "Course not found"}), 404

        courses = [c for c in courses if c.get("id") != course_id]
        save_courses(courses)
        return jsonify({"message": "Course deleted"}), 200
    except Exception as e:
        return jsonify({"error": f"Failed to delete from storage: {str(e)}"}), 500

# 7) Delete a course by id provided in request body
# DELETE /api/courses  with JSON body: {"id": 123}
@app.route("/api/courses", methods=["DELETE"])
def delete_course_by_body():
    data = request.get_json(silent=True)
    if not data or "id" not in data:
        return jsonify({"error": "Missing id in request body for deletion"}), 400

    try:
        course_id = int(data["id"])
    except Exception:
        return jsonify({"error": "Invalid id in request body"}), 400

    try:
        courses = load_courses()
        course = find_course_by_id(courses, course_id)
        if not course:
            return jsonify({"error": "Course not found"}), 404

        courses = [c for c in courses if c.get("id") != course_id]
        save_courses(courses)
        return jsonify({"message": "Course deleted"}), 200
    except Exception as e:
        return jsonify({"error": f"Failed to delete from storage: {str(e)}"}), 500

# -----------------------------
# Run the app
# -----------------------------
if __name__ == "__main__":
    # Run in debug mode for development; set to False in production
    app.run(host="0.0.0.0", port=5000, debug=True)