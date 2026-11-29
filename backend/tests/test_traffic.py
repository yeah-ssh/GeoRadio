from app.traffic import DemoProvider, detect, parse_tomtom


def test_demo_jam_detected_with_alternative():
    main, alt = DemoProvider().build()
    assert len(main.sections) == 1
    ev = detect(main, alt, pos_m=500)
    assert ev is not None and not ev.inside
    assert 550 <= ev.length_m <= 700           # "slow traffic for the next ~600 m"
    assert 10 * 60 <= ev.clear_s <= 14 * 60    # "about 12 minutes to clear"
    assert ev.alt_saves_s >= 180 and ev.alt_via
    assert ev.place == "Outer Ring Road"


def test_no_event_far_from_jam_or_after_it():
    main, alt = DemoProvider().build()
    assert detect(main, alt, pos_m=0, horizon_m=500) is None
    assert detect(main, alt, pos_m=main.sections[0].end_m + 10) is None


def test_inside_jam_remaining_shrinks():
    main, alt = DemoProvider().build()
    s = main.sections[0]
    ev = detect(main, alt, pos_m=s.start_m + 300)
    assert ev.inside and abs(ev.remaining_jam_m - (s.length_m - 300)) < 2


def test_parse_minimal_tomtom_payload():
    pts = [{"latitude": 12.9 + i * 0.001, "longitude": 77.6} for i in range(11)]
    payload = {"summary": {"lengthInMeters": 1112, "travelTimeInSeconds": 600, "noTrafficTravelTimeInSeconds": 200},
               "legs": [{"points": pts}],
               "sections": [{"sectionType": "TRAFFIC", "startPointIndex": 2, "endPointIndex": 5,
                             "simpleCategory": "JAM", "effectiveSpeedInKmh": 4, "delayInSeconds": 250},
                            {"sectionType": "TRAVEL_MODE", "startPointIndex": 0, "endPointIndex": 10}],
               "guidance": {"instructions": [{"routeOffsetInMeters": 0, "street": "Hosur Road"}]}}
    r = parse_tomtom(payload)
    assert len(r.sections) == 1 and r.sections[0].category == "JAM"
    assert 300 < r.sections[0].length_m < 360
    assert r.street_at(100) == "Hosur Road"
    assert r.remaining_s(0) > r.remaining_s(800)


def test_remaining_time_matches_total():
    main, _ = DemoProvider().build()
    assert abs(main.remaining_s(0) - main.travel_s) / main.travel_s < 0.02


def test_events_and_spoken_time():
    from datetime import datetime
    from app.events import Events, spoken_time
    assert spoken_time("19:30", "en") == "7:30 PM"
    assert spoken_time("19:30", "hi") == "शाम 7:30"
    evs = Events().nearby((12.9177, 77.6233), now=datetime(2026, 11, 29, 12, 0))  # a Sunday
    assert evs and all(e["distance_m"] < 9000 for e in evs)
    assert evs[0]["time"] >= "12:00"  # upcoming events come first
