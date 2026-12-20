from flask import Flask, jsonify, request

from weather_service import (
    ALLOWED_ACTIVITIES,
    CityNotFoundError,
    ExternalAPIError,
    analyze_city_weather,
    compare_cities,
    get_city_weather,
)


def create_app():
    app = Flask(__name__)

    @app.route("/api/health", methods=["GET"])
    def health():
        return (
            jsonify(
                {
                    "service": "Smart Weather Advisor API",
                    "status": "ok",
                    "external_api": "Open-Meteo (no API key required)",
                    "endpoints": [
                        "GET /api/health",
                        "GET /api/weather/<city>",
                        "POST /api/weather/analyze",
                        "POST /api/weather/compare",
                    ],
                }
            ),
            200,
        )

    @app.route("/api/weather/<city>", methods=["GET"])
    def city_weather(city):
        cleaned_city = city.strip()
        if not cleaned_city:
            return jsonify({"error": "City name must not be empty"}), 400

        try:
            result = get_city_weather(cleaned_city)
            return jsonify(result), 200
        except CityNotFoundError as exc:
            return jsonify({"error": str(exc)}), 404
        except ExternalAPIError as exc:
            return jsonify({"error": str(exc)}), 502

    @app.route("/api/weather/analyze", methods=["POST"])
    def weather_analyze():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({"error": "Request body must be valid JSON"}), 400

        city = data.get("city")
        if not isinstance(city, str) or not city.strip():
            return jsonify({"error": "A non-empty 'city' string is required"}), 400

        activity = data.get("activity", "outdoor")
        if not isinstance(activity, str) or activity.strip().lower() not in ALLOWED_ACTIVITIES:
            return (
                jsonify(
                    {
                        "error": (
                            "Invalid 'activity'. Allowed values: "
                            + ", ".join(ALLOWED_ACTIVITIES)
                        )
                    }
                ),
                400,
            )

        try:
            result = analyze_city_weather(city.strip(), activity.strip().lower())
            return jsonify(result), 200
        except CityNotFoundError as exc:
            return jsonify({"error": str(exc)}), 404
        except ExternalAPIError as exc:
            return jsonify({"error": str(exc)}), 502

    @app.route("/api/weather/compare", methods=["POST"])
    def weather_compare():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({"error": "Request body must be valid JSON"}), 400

        cities = data.get("cities")
        if not isinstance(cities, list) or len(cities) < 2 or len(cities) > 5:
            return (
                jsonify({"error": "'cities' must be a list of 2 to 5 city names"}),
                400,
            )

        cleaned_cities = []
        seen = set()
        for item in cities:
            if not isinstance(item, str) or not item.strip():
                return (
                    jsonify({"error": "Each item in 'cities' must be a non-empty string"}),
                    400,
                )
            normalized = item.strip()
            key = normalized.lower()
            if key in seen:
                return jsonify({"error": "Duplicate city names are not allowed"}), 400
            seen.add(key)
            cleaned_cities.append(normalized)

        activity = data.get("activity", "travel")
        if not isinstance(activity, str) or activity.strip().lower() not in ALLOWED_ACTIVITIES:
            return (
                jsonify(
                    {
                        "error": (
                            "Invalid 'activity'. Allowed values: "
                            + ", ".join(ALLOWED_ACTIVITIES)
                        )
                    }
                ),
                400,
            )

        try:
            result = compare_cities(cleaned_cities, activity.strip().lower())
            return jsonify(result), 200
        except CityNotFoundError as exc:
            return jsonify({"error": str(exc)}), 404
        except ExternalAPIError as exc:
            return jsonify({"error": str(exc)}), 502

    @app.errorhandler(400)
    def handle_bad_request(_error):
        return jsonify({"error": "Bad request"}), 400

    @app.errorhandler(404)
    def handle_not_found(_error):
        return jsonify({"error": "Resource not found"}), 404

    @app.errorhandler(405)
    def handle_method_not_allowed(_error):
        return jsonify({"error": "Method not allowed"}), 405

    @app.errorhandler(500)
    def handle_internal_error(_error):
        return jsonify({"error": "Internal server error"}), 500

    return app


app = create_app()


if __name__ == "__main__":
    app.run(debug=True, port=5000)
