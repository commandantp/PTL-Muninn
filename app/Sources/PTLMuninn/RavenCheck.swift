import AppKit
import SwiftUI

/// `PTLMuninn --raven-check`: the raven's rules, checked with no window. Every flight ends
/// exactly where the next picture starts, the logo is the logo again, Huginn comes only on
/// what the engine answered, the chances are what they say, and a seed always falls the
/// same way. It writes nothing but a scratch list of defaults, removed at the end.
@MainActor
enum RavenCheck {
    private static var failures: [String] = []
    private static var count = 0

    static func run() -> Int32 {
        poses()
        flights()
        perches()
        feathers()
        huginnRules()
        croakRules()
        stageRules()
        print(failures.isEmpty ? "raven check: \(count) checks passed"
                               : "raven check: \(failures.count) of \(count) checks failed")
        for f in failures { print("  failed: \(f)") }
        return failures.isEmpty ? 0 : 1
    }

    private static func check(_ ok: Bool, _ what: String) {
        count += 1
        if !ok { failures.append(what) }
    }

    /// Two poses are one picture.
    private static func same(_ a: RavenPose, _ b: RavenPose, _ e: Double = 1e-6) -> Bool {
        let pairs: [(Double, Double)] = [
            (a.center.x, b.center.x), (a.center.y, b.center.y), (a.size, b.size), (a.heading, b.heading),
            (a.bank, b.bank), (a.sweep, b.sweep), (a.sweepTips, b.sweepTips), (a.profile, b.profile),
            (a.fold, b.fold), (a.fan, b.fan), (a.legs, b.legs), (a.perched, b.perched), (a.dip, b.dip),
            (a.look, b.look), (a.tilt, b.tilt), (a.blink, b.blink), (a.gaze, b.gaze), (a.tuck, b.tuck),
            (a.fluff, b.fluff), (a.travel, b.travel)]
        return pairs.allSatisfy { abs($0.0 - $0.1) <= e * max(1, abs($0.0)) }
    }

    private static func finite(_ p: RavenPose) -> Bool {
        [p.center.x, p.center.y, p.size, p.heading, p.bank, p.sweep, p.sweepTips, p.look, p.tilt, p.dip]
            .allSatisfy { $0.isFinite }
    }

    /// From one picture to the next at sixty a second, the raven moves less than `step`
    /// points and changes size by less than a twentieth: no jump anywhere in the flight.
    private static func smooth(_ name: String, length: Double, step: Double = 26, _ pose: (Double) -> RavenPose) {
        var last = pose(0), worst = 0.0, grow = 0.0, broken = false
        var t = 1.0 / 60
        while t <= length + 0.2 {
            let p = pose(t)
            if !finite(p) { broken = true }
            worst = max(worst, hypot(p.center.x - last.center.x, p.center.y - last.center.y))
            grow = max(grow, abs(p.size / max(last.size, 0.0001) - 1))
            last = p
            t += 1.0 / 60
        }
        check(!broken, "\(name): every picture is a number")
        check(worst < step, "\(name): no jump (largest step \(String(format: "%.1f", worst)) pt)")
        check(grow < 0.05, "\(name): no jump in size (largest \(String(format: "%.3f", grow)))")
    }

    // ---- poses ---------------------------------------------------------------------------

    private static let logo = CGRect(x: 30, y: 12, width: 34 * 1030 / 304, height: 34)
    private static let card = CGRect(x: 330, y: 150, width: 56 * 580 / 780, height: 56)

    private static func poses() {
        let rune = LogoGeometry.rune(in: logo)
        check(rune.isLogo, "the rune is the logo's pose")
        check(LogoGeometry.emptyPatch != nil, "the logo's empty card is made from the logo itself")
        let rest = Perches.rest(.waiting, CGRect(x: 300, y: 300, width: 84, height: 113))
        check(same(PerchMoments.hop(rest, PerchMoments.hopLength + 0.01, height: 9), rest, 1e-3),
              "a hop ends at rest")
        check(same(PerchMoments.glance(rest, PerchMoments.glanceLength + 0.01), rest, 1e-3),
              "a glance at the card ends at rest")
        check(same(PerchMoments.rouse(rest, PerchMoments.rouseLength + 0.01), rest, 2e-2),
              "waking ends at rest")
        let asleep = PerchMoments.asleep(rest)
        check(asleep.tuck == 1 && asleep.blink < 0.05 && asleep.look == 1, "asleep: head tucked, eyes shut")
        smooth("falling asleep", length: PerchMoments.dozeLength, step: 2) { PerchMoments.doze(rest, $0) }
        check(same(Takeoff.pose(rest, 0, rise: CGVector(dx: 0, dy: -30), wings: RavenWings.steady), rest, 1e-6),
              "a takeoff starts where the raven stands")
    }

    // ---- flights ---------------------------------------------------------------------------

    private static func flights() {
        let rune = LogoGeometry.rune(in: logo)
        let standing = Perches.rest(.done, card)
        // Home: from the card, and from a landing under way.
        for (name, start) in [("home from the card", HomeFlight.Start(pose: standing, card: card, outcome: .verified)),
                              ("home from the pair", HomeFlight.Start(pose: PairFlight.muninnRest(card: card), mirrored: true,
                                                                      card: card, outcome: .verified)),
                              ("home in flight", HomeFlight.Start(pose: RavenLanding(from: CGPoint(x: 600, y: 480), card: card,
                                                                                     outcome: .verified).pose(0.6),
                                                                  perched: false))] {
            let flight = HomeFlight(start: start)
            check(same(flight.pose(flight.sealEnd, logo: logo), rune), "\(name): ends as the exact rune")
            check(same(flight.pose(flight.length, logo: logo), rune), "\(name): stays the rune")
            check(flight.length >= 1.2 && flight.length <= 2.3, "\(name): lasts 1.2 to 2.3 s")
            if start.perched { check(same(flight.pose(0, logo: logo), start.pose), "\(name): starts where it stood") }
            smooth(name, length: flight.length) { flight.pose($0, logo: logo) }
            var frame = StageFrame()
            flight.frame(flight.length, logo: logo, into: &frame)
            check(frame.emptyLogo == 0 && frame.glow == nil && frame.ghost == nil
                  && (frame.sprites.allSatisfy { $0.opacity < 0.001 }), "\(name): leaves nothing over the logo")
        }
        // The logo comes alive and is the logo again.
        check(same(LogoPlay.pose(0, logo: logo), rune), "the logo's play starts as the rune")
        check(same(LogoPlay.pose(LogoPlay.back, logo: logo), rune), "the logo's play ends as the rune")
        check(!same(LogoPlay.pose(0.4, logo: logo), rune), "the logo's play moves")
        smooth("the logo's play", length: LogoPlay.length, step: 3) { LogoPlay.pose($0, logo: logo) }
        // The reading flight meets the raven round the card.
        let orbit = OrbitPath.ellipse(frame: CGRect(x: 240, y: 300, width: 246, height: 213), glyph: CGSize(width: 96, height: 129))
        for asleep in [false, true] {
            let from = asleep ? PerchMoments.asleep(Perches.rest(.waiting, CGRect(x: 318, y: 420, width: 84, height: 113)))
                : Perches.rest(.waiting, CGRect(x: 318, y: 420, width: 84, height: 113))
            let flight = ReadingFlight(start: .init(pose: from, asleep: asleep))
            let offset = 0.37
            check(same(flight.pose(flight.length, orbit: orbit, orbitTime: flight.length + offset),
                       OrbitPath.pose(time: flight.length + offset, orbit)),
                  "to the card \(asleep ? "from sleep" : "awake"): meets the raven round the card exactly")
            check(same(flight.pose(0, orbit: orbit, orbitTime: offset), from), "to the card: starts where it stood")
            smooth("to the card \(asleep ? "from sleep" : "awake")", length: flight.length) {
                flight.pose($0, orbit: orbit, orbitTime: $0 + offset)
            }
        }
        // The pair: each on its own picture, looking at the other.
        let backup = CGRect(x: 380, y: 500, width: 34, height: 22)
        let working = CGRect(x: 60, y: 500, width: 34, height: 22)
        let pair = PairFlight(from: CGPoint(x: 600, y: 470))
        var end = StageFrame()
        pair.frame(PairFlight.length, card: card, backup: backup, working: working,
                   window: CGSize(width: 720, height: 820), into: &end)
        let m = end.sprites.first { $0.tint == .muninn }, h = end.sprites.first { $0.tint == .huginn }
        check(m.map { same($0.pose, RavenSprite.facing(PairFlight.muninnRest(card: card), mirrored: true).pose) } ?? false,
              "the pair: Muninn ends on the card, facing Huginn")
        check(m?.mirrored == true, "the pair: Muninn faces right")
        check(h.map { same($0.pose, PairFlight.huginnRest(backup: backup)) } ?? false,
              "the pair: Huginn ends on the backup drive, facing Muninn")
        check(end.trails.isEmpty && end.ripples.isEmpty, "the pair: no trail or ring left at the end")
        check(PairFlight.length >= 2.8 && PairFlight.length <= 3.5, "the pair: 2.8 to 3.5 s")
        for tint in [RavenRig.Tint.muninn, .huginn] {
            var last: CGPoint?, worst = 0.0
            var t = 0.0
            while t <= PairFlight.length {
                var f = StageFrame()
                pair.frame(t, card: card, backup: backup, working: working, window: CGSize(width: 720, height: 820), into: &f)
                if let s = f.sprites.first(where: { $0.tint == tint }) {
                    if let last { worst = max(worst, hypot(s.pose.center.x - last.x, s.pose.center.y - last.y)) }
                    last = s.pose.center
                }
                t += 1.0 / 60
            }
            check(worst < 26, "the pair: \(tint == .muninn ? "Muninn" : "Huginn") never jumps (\(String(format: "%.1f", worst)) pt)")
        }
        var lost = StageFrame()
        pair.frame(PairFlight.length, card: card, backup: nil, working: nil, window: CGSize(width: 720, height: 820), into: &lost)
        check(!lost.sprites.contains { $0.tint == .huginn }, "the pair with no room: Huginn goes back into his drive")
        // The landing on the done screen still ends at rest.
        let landing = RavenLanding(from: CGPoint(x: 600, y: 480), card: card, outcome: .verified)
        check(same(landing.pose(landing.length), landing.rest), "the landing ends standing on the card")
    }

    // ---- the perches -------------------------------------------------------------------------

    private static let waitingCard = CGRect(x: 318, y: 420, width: 84, height: 113)
    private static let inboxTile = CGRect(x: 328, y: 220, width: 64, height: 64)

    private static func perches() {
        // Where it may stand: on the flat of the top edge, never off it.
        let card = Perch(kind: .waiting, rect: waitingCard, unit: Perches.waitingUnit)
        let s = waitingCard.height / 780
        check(card.span.lowerBound >= waitingCard.minX + 50 * s && card.span.upperBound <= waitingCard.minX + 446 * s,
              "on the card: between its rounded corner and its cut corner")
        check(card.span.contains(card.home.x), "on the card: where it always stood is on the edge")
        check(card.feet(-500).x == card.span.lowerBound && card.feet(500).x == card.span.upperBound,
              "on the card: never off the edge")
        let tile = Perch(kind: .inbox, rect: inboxTile, unit: Perches.inboxUnit, badge: true)
        check(tile.span.lowerBound >= inboxTile.minX + inboxTile.width * 0.28
              && tile.span.upperBound <= inboxTile.maxX - inboxTile.width * 0.36,
              "on the inbox: between its rounded corners, clear of the check mark")
        check(Perch(kind: .inbox, rect: inboxTile, unit: Perches.inboxUnit).span.upperBound > tile.span.upperBound,
              "on the inbox with no check mark: more room")
        // Drawn either way, its feet are where they should be.
        for mirrored in [false, true] {
            let p = card.rest(shift: 7, mirrored: mirrored)
            check(abs(Perches.feetX(p, mirrored: mirrored) - card.feet(7).x) < 1e-6,
                  "facing \(mirrored ? "right" : "left"): its feet on the spot")
        }
        // A hop along the edge: from where it stood to where it stands, at rest at the end.
        let rest = card.rest(shift: 10, mirrored: true)
        let hop = PerchMoments.sidehop(rest, 0, dx: 10, air: 0.3)
        check(abs(hop.center.x - (rest.center.x - 10)) < 1e-6, "a hop starts where it stood")
        check(same(PerchMoments.sidehop(rest, PerchMoments.hopLength(air: 0.3) + 0.01, dx: 10, air: 0.3), rest, 2e-2),
              "a hop ends at rest where it lands")
        smooth("a hop along the edge", length: PerchMoments.hopLength(air: 0.3), step: 2) {
            PerchMoments.sidehop(rest, $0, dx: 10, air: 0.3)
        }
        check(PerchMoments.hopAir(12, jitter: 0) <= 0.4 && PerchMoments.hopAir(4, jitter: 0) >= 0.25,
              "in the air 250 to 400 ms")
        // The small things it does there all end at rest.
        for (name, length, pose) in [
            ("the nod", PerchMoments.nodLength, PerchMoments.nod),
            ("the look into the inbox", PerchMoments.peerLength, PerchMoments.peer),
            ("the look toward the projects", PerchMoments.listLength, PerchMoments.list),
            ("the tilt and blink", PerchMoments.museLength, PerchMoments.muse),
            ("the look at a card it knows", PerchMoments.recognizeLength, PerchMoments.recognize),
        ] as [(String, Double, (RavenPose, Double) -> RavenPose)] {
            check(same(pose(rest, length + 0.01), rest, 2e-2), "\(name) ends at rest")
            check(!same(pose(rest, length / 2), rest, 1e-3), "\(name) moves")
            smooth(name, length: length, step: 2) { pose(rest, $0) }
        }
        check(PerchMoments.nodLength >= 0.5 && PerchMoments.nodLength <= 0.8, "the nod: 500 to 800 ms")
        check(PerchMoments.regard(PerchMoments.regardLength + 0.01) < 1e-3, "the look at the logo ends")
        check(same(RavenPose.blend(rest, hop, 0), rest) && same(RavenPose.blend(rest, hop, 1), hop),
              "one pose turning into another starts and ends on them")

        // From the edge round the picture to its other side, facing the middle.
        let start = card.rest(shift: card.span.upperBound - card.home.x, mirrored: true)
        let to = card.feet(card.span.lowerBound + 12 - card.home.x)
        let edge = EdgeFlight(start: start, startMirrored: true, feet: to, landMirrored: true, edge: 1, peek: 0.36)
        check(same(edge.pose(0), start), "from the edge: starts where it stood")
        let landed = edge.sprite(edge.length)
        check(landed.mirrored && abs(Perches.feetX(landed.pose, mirrored: true) - to.x) < 1e-6
              && abs(landed.pose.center.y - start.center.y) < 1e-6, "from the edge: lands on the other side, facing the middle")
        check(same(edge.pose(edge.length), Perches.standing(feet: to, unit: start.size, mirrored: true)),
              "from the edge: ends at rest")
        smooth("from the edge round the card", length: edge.length) { edge.pose($0) }
        let peek = edge.pose(0.3)
        check(peek.look < 0.3 && peek.tilt < -0.3, "at the edge: it looks down over it first")
        // Lower than where it stood all the way: the words above stay clear.
        var highest = CGFloat.infinity
        var t = 0.0
        while t < edge.length { highest = min(highest, edge.pose(t).center.y); t += 1.0 / 60 }
        check(highest >= start.center.y - Perches.height(start.size) * 0.5,
              "from the edge: never far above where it stood")

        // Once round over the inbox, from where it stands; and from the air.
        let onInbox = Perch(kind: .inbox, rect: inboxTile, unit: Perches.inboxUnit, badge: true)
        let standing = onInbox.rest(shift: 6, mirrored: true)
        let loop = PerchLoop(start: standing, startMirrored: true, feet: onInbox.home, unit: onInbox.unit)
        check(same(loop.pose(0), standing), "the guardian: starts where it stood")
        check(same(loop.pose(loop.length), onInbox.rest()), "the guardian: ends on the inbox, in its own place")
        smooth("the guardian from its perch", length: loop.length) { loop.pose($0) }
        let asleep = PerchMoments.asleep(onInbox.rest())
        let fromSleep = PerchLoop(start: asleep, startMirrored: false, feet: onInbox.home, unit: onInbox.unit)
        smooth("the guardian from sleep", length: fromSleep.length) { fromSleep.pose($0) }
        let flying = edge.pose(EdgeFlight(start: start, startMirrored: true, feet: to, landMirrored: true, edge: 1).loopStart + 0.4)
        let fromAir = PerchLoop(start: flying, startMirrored: false, standing: false, feet: onInbox.home, unit: onInbox.unit)
        check(same(fromAir.pose(0), flying), "the guardian from the air: starts where it is")
        check(same(fromAir.pose(fromAir.length), onInbox.rest()), "the guardian from the air: ends on the inbox")
        smooth("the guardian from the air", length: fromAir.length) { fromAir.pose($0) }

        // Out of the logo after an eject: the exact rune, then a curve to the perch.
        let rune = LogoGeometry.rune(in: logo)
        for (name, after, celebrate) in [("to the waiting card", LogoDeparture.After.none, false),
                                         ("to the inbox", .peer, false), ("to the projects", .list, false),
                                         ("to the inbox, celebrating", .none, true)] {
            let perch = name.contains("card") ? card : onInbox
            let out = LogoDeparture(feet: perch.home, unit: perch.unit, after: after, celebrate: celebrate)
            check(same(out.pose(0, logo: logo), rune), "out of the logo \(name): starts as the exact rune")
            check(same(out.pose(out.landed, logo: logo), perch.rest()), "out of the logo \(name): lands on its perch")
            check(same(out.pose(out.length, logo: logo), perch.rest(), 2e-2), "out of the logo \(name): at rest at the end")
            check(out.emptyLogo(0.2) > 0.99 && out.emptyLogo(out.length) < 1e-6,
                  "out of the logo \(name): the logo empty while he is out of it, the mark again once he stands")
            smooth("out of the logo \(name)", length: out.length) { out.pose($0, logo: logo) }
            if !celebrate {
                check(abs(LogoDeparture.wake - 0.4) < 1e-9 && abs(LogoDeparture.wake + out.arrive - 1.5) < 0.01,
                      "out of the logo: the rune wakes in 0.4 s, his feet touch 1.5 s after it starts")
            }
        }
        // To the card being read from the logo, and from the air.
        let orbit = OrbitPath.ellipse(frame: CGRect(x: 240, y: 300, width: 246, height: 213), glyph: CGSize(width: 96, height: 129))
        let offset = 0.37
        let fromLogo = ReadingFlight(start: .init(pose: RavenPose(), from: .logo))
        check(same(fromLogo.pose(0, orbit: orbit, orbitTime: offset, logo: logo), rune), "to the card from the logo: starts as the rune")
        check(same(fromLogo.pose(fromLogo.length, orbit: orbit, orbitTime: fromLogo.length + offset, logo: logo),
                   OrbitPath.pose(time: fromLogo.length + offset, orbit)), "to the card from the logo: meets the raven round the card")
        smooth("to the card from the logo", length: fromLogo.length) {
            fromLogo.pose($0, orbit: orbit, orbitTime: $0 + offset, logo: logo)
        }
        let inAir = ReadingFlight(start: .init(pose: flying, from: .flying))
        check(same(inAir.pose(0, orbit: orbit, orbitTime: offset), flying), "to the card from the air: starts where it is")
        check(same(inAir.pose(inAir.length, orbit: orbit, orbitTime: inAir.length + offset),
                   OrbitPath.pose(time: inAir.length + offset, orbit)), "to the card from the air: meets the raven round the card")
        smooth("to the card from the air", length: inAir.length) { inAir.pose($0, orbit: orbit, orbitTime: $0 + offset) }
        // From the raven round the card onto the card's screen.
        let round = OrbitPath.pose(time: 1.3, orbit)
        let onto = OrbitLanding(from: round)
        let small = Perch(kind: .card, rect: CGRect(x: 343, y: 110, width: 33, height: 44), unit: Perches.cardUnit)
        check(same(onto.pose(0, feet: small.home, unit: small.unit), round), "onto the card's screen: starts round the card")
        check(same(onto.pose(OrbitLanding.length, feet: small.home, unit: small.unit), small.rest()),
              "onto the card's screen: stands on the card")
        smooth("onto the card's screen", length: OrbitLanding.length) { onto.pose($0, feet: small.home, unit: small.unit) }
    }

    // ---- the feather ------------------------------------------------------------------------

    private static func feathers() {
        let a = FeatherFall(seed: 42, born: 0, origin: CGPoint(x: 300, y: 300), velocity: CGVector(dx: 0, dy: -130))
        let b = FeatherFall(seed: 42, born: 0, origin: CGPoint(x: 300, y: 300), velocity: CGVector(dx: 0, dy: -130))
        let c = FeatherFall(seed: 43, born: 0, origin: CGPoint(x: 300, y: 300), velocity: CGVector(dx: 0, dy: -130))
        let same = stride(from: 0.0, to: a.length, by: 0.1).allSatisfy {
            a.state($0)!.at == b.state($0)!.at && a.state($0)!.angle == b.state($0)!.angle
        }
        check(same, "a feather of the same seed falls the same way")
        check(a.state(1.5)!.at != c.state(1.5)!.at, "another seed falls another way")
        check(a.length >= 2 && a.length <= 3, "a feather falls for 2 to 3 s")
        check(a.size >= 8 && a.size <= 14, "a feather is 8 to 14 points long")
        check(a.state(a.length) == nil, "a feather is gone when it has fallen")
        check(a.state(a.length - 0.01)!.opacity < 0.05, "a feather fades before it goes")
        var falls = 0.0
        for seed in 1...200 {
            let f = FeatherFall(seed: UInt64(seed), born: 0, origin: .zero, velocity: CGVector(dx: 0, dy: -130))
            falls += Double(f.state(f.length * 0.9)!.at.y)
        }
        check(falls / 200 > 20, "feathers fall, slowly (\(Int(falls / 200)) pt in nine tenths of their time)")
        var dice = Dice(seed: 7)
        var hits = 0
        for _ in 0..<100_000 where dice.next() < 0.05 { hits += 1 }
        check(abs(Double(hits) / 100_000 - 0.05) < 0.003, "one takeoff in twenty drops a feather (\(hits) in 100000)")
    }

    // ---- Huginn's rules --------------------------------------------------------------------

    private static let goodSafe = JSONValue.parse("""
        {"safe": true, "copies": 2, "reasons": [], "why": [],
         "counts": {"on_card": 1038, "covered": 633, "not_kept": 405, "quick_look": 0},
         "places": [{"role": "working", "name": "GEKO 1-1", "connected": true, "files": 633, "of": 633},
                    {"role": "backup", "name": "DRAGON 2-1", "connected": true, "files": 633, "of": 633}]}
        """)
    private static let goodRun = JSONValue.parse("""
        {"state": "completed", "done": 633, "failed": 0, "left": 0}
        """)

    private static func huginnRules() {
        check(DuetCheck.eligible(runs: [goodRun, .null], safe: goodSafe), "Huginn: two checked copies, all done")
        func changed(_ json: JSONValue, _ path: [String], _ value: JSONValue) -> JSONValue {
            guard let key = path.first else { return value }
            switch json {
            case .object(var o):
                o[key] = changed(o[key] ?? .null, Array(path.dropFirst()), value)
                return .object(o)
            case .array(var a):
                if let i = Int(key), a.indices.contains(i) { a[i] = changed(a[i], Array(path.dropFirst()), value) }
                return .array(a)
            default:
                return json
            }
        }
        let no: [(String, [JSONValue], JSONValue)] = [
            ("a failed file", [changed(goodRun, ["failed"], .number(1))], goodSafe),
            ("a file left", [changed(goodRun, ["left"], .number(2))], goodSafe),
            ("a run with errors", [changed(goodRun, ["state"], .string("completed_with_errors"))], goodSafe),
            ("a run cut short", [changed(goodRun, ["state"], .string("interrupted"))], goodSafe),
            ("nothing copied", [changed(goodRun, ["done"], .number(0))], goodSafe),
            ("one safe copy", [goodRun], changed(goodSafe, ["copies"], .number(1))),
            ("not safe", [goodRun], changed(goodSafe, ["safe"], .bool(false))),
            ("a reason", [goodRun], changed(goodSafe, ["reasons"], .array([.string("x")]))),
            ("files known by a quick look", [goodRun], changed(goodSafe, ["counts", "quick_look"], .number(3))),
            ("the same drive twice", [goodRun], changed(goodSafe, ["places", "1", "name"], .string("GEKO 1-1"))),
            ("the backup drive away", [goodRun], changed(goodSafe, ["places", "1", "connected"], .bool(false))),
            ("the backup drive short", [goodRun], changed(goodSafe, ["places", "1", "files"], .number(600))),
            ("the import failed before the copy", [changed(goodRun, ["failed"], .number(2)), goodRun], goodSafe),
            ("no answer from the engine", [goodRun], .null),
        ]
        for (name, runs, safe) in no {
            check(!DuetCheck.eligible(runs: runs, safe: safe), "no Huginn with \(name)")
        }
        let store = UserDefaults(suiteName: "muninn-raven-check")!
        store.removePersistentDomain(forName: "muninn-raven-check")
        defer { store.removePersistentDomain(forName: "muninn-raven-check") }
        let ledger = DuetLedger(store: store)
        let now = Date()
        check(ledger.decide(eligible: false, roll: 0, now: now) == nil, "Huginn: never when not eligible")
        check(ledger.decide(eligible: true, roll: 0.99, now: now) == .first, "Huginn: comes the first time, whatever the dice")
        check(ledger.decide(eligible: true, roll: 0.99, now: now) == .first, "Huginn: not counted until he is seen")
        ledger.shown(now: now)
        check(ledger.decide(eligible: true, roll: 0, now: now.addingTimeInterval(7200)) == nil, "Huginn: never twice in a row")
        ledger.passed()
        check(ledger.decide(eligible: true, roll: 0, now: now.addingTimeInterval(600)) == nil, "Huginn: not within the hour")
        check(ledger.decide(eligible: true, roll: 0.01, now: now.addingTimeInterval(7200)) == .again, "Huginn: comes again by chance")
        check(ledger.decide(eligible: true, roll: 0.5, now: now.addingTimeInterval(7200)) == nil, "Huginn: not by most dice")
    }

    // ---- the croak ---------------------------------------------------------------------------

    /// The croak says "all is well" to someone who is not looking: never after a failure.
    private static func croakRules() {
        func run(_ state: String, done: Int = 633, failed: Int = 0, left: Int = 0) -> JSONValue {
            JSONValue.parse(#"{"state": "\#(state)", "done": \#(done), "failed": \#(failed), "left": \#(left)}"#)
        }
        func card(_ why: String, unreadable: Int = 0) -> JSONValue {
            JSONValue.parse(#"{"safe": false, "why": [\#(why)], "counts": {"unreadable": \#(unreadable)}}"#)
        }
        let good = run("completed")
        let one = card(#"{"code": "no_second_copy", "count": 633}"#)
        check(Croak.earned(by: [.null, good], safe: one), "croak: an import that went well, no second copy yet")
        check(Croak.earned(by: [good, good], safe: card("")), "croak: an import and the copy of the card after it")
        let silent: [(String, [JSONValue])] = [
            ("one file that failed", [.null, run("completed_with_errors", done: 632, failed: 1, left: 1)]),
            ("a failed file, whatever the state says", [.null, run("completed", failed: 1)]),
            ("a file left", [.null, run("completed", left: 1)]),
            ("a run stopped by the person", [.null, run("cancelled", done: 10, left: 623)]),
            ("a run cut short", [.null, run("interrupted", done: 10, left: 623)]),
            ("an import that failed before a good copy", [run("completed_with_errors", failed: 1, left: 1), good]),
            ("a good import before a copy that failed", [good, run("completed_with_errors", failed: 1, left: 1)]),
            ("no run at all", [.null, .null]),
            ("an answer that says nothing", [.null, JSONValue.parse("{}")]),
        ]
        for (name, runs) in silent { check(!Croak.earned(by: runs, safe: one), "no croak after \(name)") }
        let unread = #"{"code": "unreadable", "count": 1}"#
        check(!Croak.earned(by: [.null, good], safe: card(unread, unreadable: 1)), "no croak with a photo the card could not give")
        check(!Croak.earned(by: [good, good], safe: card(unread)), "no croak with a folder the card could not list")

        let store = UserDefaults(suiteName: "muninn-raven-check")!
        store.removePersistentDomain(forName: "muninn-raven-check")
        defer { store.removePersistentDomain(forName: "muninn-raven-check") }
        check(Croak.isOn(in: store), "croak: on until it is turned off")
        Croak.set(false, in: store)
        check(!Croak.isOn(in: store), "croak: off stays off")
        Croak.set(true, in: store)
        check(Croak.isOn(in: store), "croak: on again")

        let voice = Croak()
        check(voice.length > 0.3 && voice.length < 3, "croak: the sound is in the app, and short (\(voice.length) s)")
        check(voice.play(volume: 0), "croak: macOS can play it")
        check(AppModel().croak == nil, "croak: pictures are silent")
    }

    // ---- the director ------------------------------------------------------------------------

    /// What waits on the home screen of a check: nothing (the plain wait for a card), or the
    /// inbox with photos, projects or nothing left in it.
    enum Home { case bare, photos, projects, clear }

    private static func places(_ screen: AppModel.Screen, home: Home = .bare, known: Bool = false) -> RavenPlaces {
        var p = RavenPlaces()
        p.window = CGSize(width: 720, height: 820)
        p.logo = logo
        p.header = CGRect(x: 0, y: 0, width: 720, height: 60)
        switch screen {
        case .done:
            p.done = card
            p.working = CGRect(x: 60, y: 500, width: 34, height: 22)
            p.backup = CGRect(x: 380, y: 500, width: 34, height: 22)
        case .noCard:
            switch home {
            case .bare: p.waiting = waitingCard
            case .photos: p.inbox = inboxTile; p.inboxMood = .photos
            case .projects: p.inbox = inboxTile; p.inboxMood = .projects; p.inboxBadge = true
            case .clear: p.inbox = inboxTile; p.inboxMood = .clear; p.inboxBadge = true
            }
        case .card: p.card = CGRect(x: 343, y: 110, width: 33, height: 44); p.cardKnown = known
        case .reading: p.orbit = CGRect(x: 240, y: 300, width: 246, height: 213); p.orbitGlyph = CGSize(width: 96, height: 129)
        default: break
        }
        return p
    }

    /// Ravens of Muninn's colour drawn at `t`: never more than one.
    private static func muninns(_ s: RavenStage, _ t: Double) -> Int {
        s.compose(t, s.seen, screen: s.screen, outcome: s.outcome).sprites
            .filter { $0.tint == .muninn && $0.opacity > 0.05 }.count
    }

    private static func stageRules() {
        let store = UserDefaults(suiteName: "muninn-raven-check")!
        store.removePersistentDomain(forName: "muninn-raven-check")
        defer { store.removePersistentDomain(forName: "muninn-raven-check") }
        func fresh(_ screen: AppModel.Screen, home: Home = .bare, known: Bool = false) -> RavenStage {
            let s = RavenStage()
            s.filmTime = 10
            s.ledger = DuetLedger(store: store)
            s.dice = Dice(seed: 99)
            s.featherChance = 0
            s.saw(places(screen, home: home, known: known), screen: screen)
            return s
        }
        /// The whole of what plays now, at sixty pictures a second: one Muninn at most.
        func oneMuninn(_ s: RavenStage, _ name: String) {
            guard let act = s.act else { return }
            var t = act.since, worst = 0
            while t <= act.since + act.length + 0.1 {
                worst = max(worst, muninns(s, t))
                t += 1.0 / 60
            }
            check(worst <= 1, "\(name): one Muninn at a time (\(worst) seen)")
        }
        // An eject from the done screen: home into the logo, with the card going away.
        var s = fresh(.done)
        s.screenChanged(from: .done, to: .noCard, .init(ejected: true, outcome: .verified))
        check(s.act?.kind == .home, "an eject from the done screen sends the raven home")
        check(s.act?.home?.start.card == card, "the ejected card goes away")
        s.saw(places(.noCard, home: .photos), screen: .noCard)
        check(s.restMuninn(s.seen, screen: .noCard) == nil, "home: no second raven on the inbox")
        oneMuninn(s, "the flight home")
        // Then it rests in the logo, and comes out 2.85 s after the flight home ended.
        let homeEnds = 10 + (s.act?.length ?? 0)
        check(s.nextWake() == nil, "nothing waits on a timer while the flight home plays")
        s.filmTime = homeEnds + 0.01
        let out = s.nextWake()
        check(s.inLogo && out?.what == .depart && abs((out?.at ?? 0) - (homeEnds + 0.01 + RavenStage.logoRest)) < 1e-6,
              "after the flight home: rests in the logo, out 2.85 s later")
        check(s.restMuninn(s.seen, screen: .noCard) == nil && muninns(s, homeEnds + 1) == 0,
              "resting in the logo: no raven anywhere else")
        s.filmTime = homeEnds + 0.01 + RavenStage.logoRest
        s.filmWake()
        check(s.act?.kind == .emerge && !s.inLogo, "out of the logo, to the inbox")
        check(s.act?.departure?.after == .peer, "on an inbox with photos: it lands and looks into it")
        oneMuninn(s, "out of the logo")
        s.filmTime = homeEnds + 0.01 + RavenStage.logoRest + (s.act?.length ?? 0) + 0.01
        check(s.nextWake() != nil && s.restMuninn(s.seen, screen: .noCard)?.kind == .inbox, "then it stands on the inbox")
        // The same, to the card that waits, to the projects, to an inbox with nothing left.
        for (home, after) in [(Home.bare, LogoDeparture.After.none), (.projects, .list), (.clear, .none)] {
            s = fresh(.done)
            s.screenChanged(from: .done, to: .noCard, .init(ejected: true))
            s.saw(places(.noCard, home: home), screen: .noCard)
            s.filmTime = 10 + (s.act?.length ?? 0) + 0.01
            s.filmWake()
            s.filmTime! += RavenStage.logoRest
            s.filmWake()
            check(s.act?.kind == .emerge && s.act?.departure?.after == after, "out of the logo, then: \(home)")
            check(s.act?.departure?.celebrate == false, "out of the logo after an eject: never a celebration")
        }
        // A click on the logo while it rests there: out at once, and not again later.
        s = fresh(.done)
        s.screenChanged(from: .done, to: .noCard, .init(ejected: true))
        s.saw(places(.noCard, home: .photos), screen: .noCard)
        s.filmTime = 10 + (s.act?.length ?? 0) + 0.5
        _ = s.nextWake()
        s.logoTapped()
        check(s.act?.kind == .emerge && !s.inLogo, "the logo clicked while it rests: out it comes")
        s.filmTime! += (s.act?.length ?? 0) + 0.01
        check(s.nextWake()?.what != .depart && !s.inLogo, "and the departure does not come again")
        // A change of screen while it rests: out a moment after the new screen shows.
        s = fresh(.done)
        s.screenChanged(from: .done, to: .noCard, .init(ejected: true))
        s.filmTime = 10 + (s.act?.length ?? 0) + 0.5
        s.screenChanged(from: .noCard, to: .settings, .init())
        check(s.inLogo && s.nextWake() == nil, "on a screen with no perch: it stays in the logo")
        s.screenChanged(from: .settings, to: .noCard, .init())
        s.saw(places(.noCard, home: .photos), screen: .noCard)
        let again = s.nextWake()
        check(again?.what == .depart && abs((again?.at ?? 0) - (s.now() + RavenStage.logoRestAgain)) < 1e-6,
              "back on the inbox: out 1 s later")
        // A card while it rests in the logo: from the logo straight to the card being read.
        s = fresh(.done)
        s.screenChanged(from: .done, to: .noCard, .init(ejected: true))
        s.saw(places(.noCard, home: .photos), screen: .noCard)
        s.filmTime = 10 + (s.act?.length ?? 0) + 1
        s.screenChanged(from: .noCard, to: .reading, .init())
        s.saw(places(.reading), screen: .reading)
        check(s.act?.kind == .reading && s.act?.reading?.start.from == .logo && !s.inLogo,
              "a card while it rests in the logo: it flies from the logo")
        oneMuninn(s, "to the card from the logo")
        // A card while it comes out of the logo: on from where it is.
        s = fresh(.done)
        s.screenChanged(from: .done, to: .noCard, .init(ejected: true))
        s.saw(places(.noCard, home: .photos), screen: .noCard)
        s.filmTime = 10 + (s.act?.length ?? 0) + 0.01
        s.filmWake()
        s.filmTime! += RavenStage.logoRest
        s.filmWake()
        s.filmTime! += 0.9
        s.screenChanged(from: .noCard, to: .reading, .init())
        check(s.act?.kind == .reading && s.act?.reading?.start.from == .flying, "a card as it comes out: on from the air")
        // Reduce Motion: no rest in the logo, the raven simply stands.
        s = fresh(.done)
        s.setReduceMotion(true)
        s.screenChanged(from: .done, to: .noCard, .init(ejected: true))
        s.saw(places(.noCard, home: .photos), screen: .noCard)
        check(s.act == nil && !s.inLogo && s.restMuninn(s.seen, screen: .noCard) != nil,
              "Reduce Motion: no flight home, the raven stands on the inbox")
        s.inboxCleared(finished: true, hid: false)
        check(s.act == nil, "Reduce Motion: the guardian simply stands")
        // In the window the layer may see the new screen before the stage hears of the
        // change: the raven leaving is still found where it stood.
        s = fresh(.done)
        s.saw(places(.noCard), screen: .noCard)
        s.screenChanged(from: .done, to: .noCard, .init(ejected: true, outcome: .verified))
        check(s.act?.kind == .home && s.act?.home?.start.card == card,
              "home, when the window shows the new screen first")
        s = fresh(.noCard)
        s.saw(places(.reading), screen: .reading)
        s.screenChanged(from: .noCard, to: .reading, .init())
        check(s.act?.kind == .reading, "a card in, when the window shows the new screen first")
        // The feather: on a takeoff that may bring one, never from a card with failed files.
        s = fresh(.done)
        s.saw(places(.done), screen: .done, outcome: .verified)
        s.featherChance = 1
        s.screenChanged(from: .done, to: .noCard, .init(ejected: true, outcome: .verified))
        check(s.feather != nil, "a takeoff may drop a feather")
        s = fresh(.done)
        s.saw(places(.done), screen: .done, outcome: .failed)
        s.featherChance = 1
        s.screenChanged(from: .done, to: .noCard, .init(ejected: true, outcome: .failed))
        check(s.act?.kind == .home && s.feather == nil, "no feather from a card with files that failed")
        // From a screen with no raven: only the logo's light, then out of the logo as well.
        s = fresh(.card)
        var noRoom = places(.card); noRoom.card = nil
        s.saw(noRoom, screen: .card)
        s.screenChanged(from: .card, to: .noCard, .init(ejected: true))
        check(s.act?.kind == .seal && s.inLogo, "an eject with no raven on screen: the logo's light only")
        // An eject from the card with nothing new: home into the logo, the card going away.
        s = fresh(.card, known: true)
        s.screenChanged(from: .card, to: .noCard, .init(ejected: true))
        check(s.act?.kind == .home && s.act?.home?.start.card != nil, "an eject from a card with nothing new: home")
        // A card pulled out, or an eject that failed: nothing.
        s = fresh(.done)
        s.screenChanged(from: .done, to: .noCard, .init(ejected: false))
        check(s.act == nil && !s.inLogo, "a card pulled out plays nothing")
        // Huginn: the first time, once his drive is seen; the next operation, not.
        s = fresh(.running)
        s.screenChanged(from: .running, to: .done, .init(spot: CGPoint(x: 600, y: 470), duetEligible: true, outcome: .verified))
        check(s.act?.kind == .pair, "Huginn comes the first time")
        check(!store.bool(forKey: DuetLedger.firstKey), "Huginn is not counted before he is seen")
        s.saw(places(.done), screen: .done)
        check(store.bool(forKey: DuetLedger.firstKey) && s.pairStands, "Huginn is counted once seen")
        s.filmTime = 20
        s.ravenTapped(at: nil)
        check(s.moment == nil && s.pairStands, "the pair: no hop, they stay as they landed")
        s = fresh(.running)
        s.screenChanged(from: .running, to: .done, .init(spot: CGPoint(x: 600, y: 470), duetEligible: true, outcome: .verified))
        check(s.act?.kind == .landing, "never twice in a row: the usual landing")
        // The done screen laid out before the stage hears of the change: settled at once.
        store.removePersistentDomain(forName: "muninn-raven-check")
        s = fresh(.running)
        s.saw(places(.done), screen: .done)
        s.screenChanged(from: .running, to: .done, .init(spot: CGPoint(x: 600, y: 470), duetEligible: true, outcome: .verified))
        check(s.act?.kind == .pair && s.pairStands && store.bool(forKey: DuetLedger.firstKey),
              "Huginn, when the window shows the done screen first")
        s = fresh(.running)
        s.screenChanged(from: .running, to: .done, .init(spot: CGPoint(x: 600, y: 470), duetEligible: true, outcome: .verified))
        check(s.act?.kind == .landing, "and not twice in a row then either")
        // No room for Huginn: the usual landing, and he is not counted.
        store.removePersistentDomain(forName: "muninn-raven-check")
        s = fresh(.running)
        s.screenChanged(from: .running, to: .done, .init(spot: CGPoint(x: 600, y: 470), duetEligible: true, outcome: .verified))
        var cramped = places(.done); cramped.backup = nil
        s.saw(cramped, screen: .done)
        check(s.act?.kind == .landing && !store.bool(forKey: DuetLedger.firstKey), "no room for Huginn: not counted")
        // Not eligible: the landing as before.
        s = fresh(.running)
        s.screenChanged(from: .running, to: .done, .init(spot: CGPoint(x: 600, y: 470), duetEligible: false, outcome: .backupPending))
        check(s.act?.kind == .landing, "an operation not fully safe: the usual landing")

        // The inbox: the raven already stands on it, whatever waits; the card that waits
        // when nothing was ever imported.
        s = fresh(.noCard, home: .photos)
        check(s.restMuninn(s.seen, screen: .noCard)?.kind == .inbox && s.act == nil,
              "the inbox with photos: already standing on it, no entrance")
        check(fresh(.noCard).restMuninn(places(.noCard), screen: .noCard)?.kind == .waiting,
              "nothing imported yet: on the card that waits")
        check(fresh(.noCard, home: .clear).restMuninn(places(.noCard, home: .clear), screen: .noCard)?.kind == .inbox,
              "back to an inbox already cleared: on it, no guardian")
        var tight = places(.noCard, home: .photos)
        tight.header = CGRect(x: 0, y: 0, width: 720, height: inboxTile.minY - 4 - Perches.height(0.06))
        let smaller = fresh(.noCard, home: .photos)
        smaller.saw(tight, screen: .noCard)
        let unit = smaller.restMuninn(tight, screen: .noCard)?.sprite.pose.size ?? 0
        check(unit > 0.059 && unit < Perches.inboxUnit, "little room over the inbox: a smaller raven")
        tight.header = CGRect(x: 0, y: 0, width: 720, height: inboxTile.minY - 4)
        smaller.saw(tight, screen: .noCard)
        check(smaller.restMuninn(tight, screen: .noCard) == nil, "no room over the inbox: no raven")
        // By itself on the inbox: a look at what waits, a tilt; asleep after a long while.
        for (home, kind) in [(Home.photos, RavenStage.MomentKind.peer), (.projects, .list), (.clear, .muse)] {
            s = fresh(.noCard, home: home)
            let next = s.nextWake()
            check(next?.what == .glance && (next?.at ?? 0) >= 30 && (next?.at ?? 0) <= 50,
                  "on the inbox: a first look by itself 20 to 40 s on")
            s.filmTime = next?.at ?? 0
            s.filmWake()
            check(s.moment?.kind == kind, "on the inbox (\(home)): it looks at what waits")
        }
        s = fresh(.noCard, home: .photos)
        var sleep = 0.0
        for _ in 0..<6 {
            guard let next = s.nextWake() else { break }
            s.filmTime = max(next.at, s.filmTime!)
            s.filmWake()
            if s.moment?.kind == .doze { sleep = s.filmTime! - 10; break }
            s.filmTime! += 2
        }
        check(sleep >= 100 && sleep <= 160, "on the inbox: asleep only after 100 to 160 s with nothing done")
        // The card's screen: a card it knows, it looks at a moment after it lands.
        s = fresh(.card, known: true)
        let knows = s.nextWake()
        check(knows?.what == .glance && (knows?.at ?? 0) - 10 <= 2.5, "a card it knows: a look at it soon")
        s.filmTime = knows?.at ?? 0
        s.filmWake()
        check(s.moment?.kind == .recognize, "a card it knows: it recognizes it")
        s = fresh(.card)
        check((s.nextWake()?.at ?? 0) - 10 >= 25, "a new card: the first look later")
        // From the raven round the card onto the card's screen.
        s = fresh(.reading)
        s.filmOrbitTime = 1.1
        s.screenChanged(from: .reading, to: .card, .init())
        s.saw(places(.card, known: true), screen: .card)
        check(s.act?.kind == .settle, "the card read: the raven settles on its card")
        oneMuninn(s, "onto the card's screen")

        // The card read, and its screen has no room for him (a small window): home into the
        // logo, with no light; out again once the window shows the card.
        s = fresh(.reading)
        s.filmOrbitTime = 1.1
        s.screenChanged(from: .reading, to: .card, .init())
        var noCard = places(.card); noCard.card = nil
        s.saw(noCard, screen: .card)
        check(s.act?.kind == .home && s.inLogo && s.act?.home?.start.glow == false,
              "no room on the card's screen: home into the logo, no light")
        oneMuninn(s, "home from the flight round the card")
        s.filmTime = 10 + (s.act?.length ?? 0) + 0.01
        check(s.nextWake() == nil, "no room: he stays in the logo")
        s.saw(places(.card, known: true), screen: .card)
        check(s.nextWake()?.what == .depart, "the window larger: out to the card")
        // The card read, then a question: home into the logo, no light.
        s = fresh(.reading)
        s.filmOrbitTime = 1.1
        s.screenChanged(from: .reading, to: .question, .init())
        check(s.act?.kind == .home && s.act?.home?.start.glow == false, "a question after reading: home, no light")

        // Clicks: a hop away from the click, then on the same way, farther, to the edge,
        // then round the picture to its other side. Never off the edge.
        s = fresh(.noCard)
        let perch = s.perch(s.seen, screen: .noCard)!
        let body = s.tapTarget(s.seen, screen: .noCard) ?? Perches.body(perch.rest(), mirrored: false)
        s.ravenTapped(at: CGPoint(x: body.maxX - 2, y: body.midY))
        check(s.moment?.kind == .sidehop && s.spot.shift < 0 && !s.spot.mirrored,
              "a click on its right: it hops left, facing the way it goes")
        let first = -s.spot.shift
        check(first >= 4 && first <= 13.5, "a hop of 4 to 12 points (\(String(format: "%.1f", first)))")
        s.filmTime! += 0.2
        s.ravenTapped(at: CGPoint(x: body.maxX - 2, y: body.midY))
        check(abs(-s.spot.shift - first) < 1e-6, "a click in the air does nothing")
        s.filmTime! += 0.6
        s.ravenTapped(at: CGPoint(x: body.minX + 2, y: body.midY))
        let second = -s.spot.shift - first
        check(second > 0 && s.spot.streak == 2, "clicked again: on the same way")
        var hops = 2, flew = false
        var everOff = false
        for _ in 0..<12 {
            s.filmTime! += 0.9
            let before = s.spot.shift
            s.ravenTapped(at: nil)
            if s.act?.kind == .edge { flew = true; break }
            hops += 1
            if !perch.span.contains(perch.feet(s.spot.shift).x) || abs(perch.clamped(s.spot.shift) - s.spot.shift) > 1e-6 {
                everOff = true
            }
            if s.spot.shift >= before { everOff = true }
        }
        check(flew && !everOff, "hops to the edge (\(hops) hops), then off round the card")
        check(!s.spot.mirrored && s.spot.shift > 0, "lands on the other side, facing the middle")
        oneMuninn(s, "round the card from its edge")
        s.filmTime! += 0.3
        s.ravenTapped(at: nil)
        check(s.moment == nil, "no click while it flies")
        // Asleep, a click wakes it.
        s = fresh(.noCard)
        s.film(.doze)
        s.filmTime = 10 + PerchMoments.dozeLength + 0.01
        s.ravenTapped(at: nil)
        check(s.moment?.kind == .rouse && !s.asleep, "asleep, a click wakes it")
        // A while after its last hop, back toward the middle by itself.
        s = fresh(.noCard)
        s.ravenTapped(at: CGPoint(x: 0, y: 0))
        let away = s.spot.shift
        s.filmTime! += 2
        let back = s.nextWake()
        check(back?.what == .back && (back?.at ?? 0) >= 10 + 25, "a while after a hop: back toward the middle")
        s.filmTime = back?.at ?? 0
        s.filmWake()
        check(s.moment?.kind == .sidehop && s.moment?.quiet == true && abs(s.spot.shift) < abs(away),
              "back toward the middle, quietly")
        // A new screen, or another picture to stand on: from its own place again.
        s = fresh(.noCard)
        s.ravenTapped(at: CGPoint(x: 0, y: 0))
        s.saw(places(.noCard, home: .photos), screen: .noCard)
        check(s.spot.shift == 0 && s.moment == nil, "another perch: from its own place")
        s.ravenTapped(at: CGPoint(x: 0, y: 0))
        s.screenChanged(from: .noCard, to: .settings, .init())
        check(s.spot.shift == 0 && s.moment == nil, "a new screen: from its own place")

        // Hide for now: a nod when more is left, the guardian when nothing is.
        s = fresh(.noCard, home: .projects)
        s.inboxCleared(finished: false, hid: true)
        check(s.moment?.kind == .nod, "a project hidden, more to do: a nod")
        let nod = s.moment?.since
        s.filmTime! += 0.2
        s.inboxCleared(finished: false, hid: true)
        check(s.moment?.since == nod, "two hides at once: one nod, nothing queued")
        s.filmTime! += 1
        s.inboxCleared(finished: false, hid: false)
        check(s.act == nil, "work still waits: no guardian")
        s.inboxCleared(finished: true, hid: true)
        check(s.act?.kind == .guardian && s.act?.startStanding == true, "the last project hidden: the guardian, from its perch")
        oneMuninn(s, "the guardian")
        s = fresh(.noCard, home: .clear)
        s.ravenTapped(at: CGPoint(x: 0, y: 0))
        s.filmTime! += 2
        s.inboxCleared(finished: true, hid: false)
        check(s.act?.kind == .guardian && s.spot.shift == 0, "the guardian lands in the inbox's own place")
        s.screenChanged(from: .noCard, to: .settings, .init())
        s.screenChanged(from: .settings, to: .noCard, .init())
        check(s.act == nil, "back to an inbox already cleared: no guardian")
        // The eject wins over the guardian; resting in the logo, the guardian is the way out.
        s = fresh(.done)
        s.screenChanged(from: .done, to: .noCard, .init(ejected: true))
        s.saw(places(.noCard, home: .clear), screen: .noCard)
        s.inboxCleared(finished: true, hid: false)
        check(s.act?.kind == .home, "an eject to a cleared inbox: the flight home wins")
        s.filmTime = 10 + (s.act?.length ?? 0) + 0.5
        s.inboxCleared(finished: true, hid: false)
        check(s.act?.kind == .emerge && s.act?.departure?.celebrate == true,
              "cleared while it rests in the logo: out it comes, once round on the way")
        // A card goes in: from the card that waits, from the inbox (the tile going from under it).
        s = fresh(.noCard)
        s.screenChanged(from: .noCard, to: .reading, .init())
        check(s.act?.kind == .reading && s.act?.reading?.start.relocate == true, "a card in: the raven flies to it")
        check(s.hidesOrbitRaven(at: s.now()), "one raven at a time: the orbit's waits for it")
        s = fresh(.noCard, home: .photos)
        s.screenChanged(from: .noCard, to: .reading, .init())
        check(s.act?.kind == .reading && s.act?.reading?.start.relocate == false && s.act?.reading?.start.ghost != nil,
              "a card in while it stands on the inbox: off the inbox, the tile going")
        // Asleep when the card goes in: it wakes on the card being read, then flies.
        s = fresh(.noCard)
        s.film(.doze)
        s.filmTime = 10 + PerchMoments.dozeLength
        s.filmEndMoment(asleep: true)
        s.filmTime = 15
        let sleeper = s.muninnNow(15)
        check(sleeper?.asleep == true && sleeper?.standing == true, "asleep, it still stands")
        s.screenChanged(from: .noCard, to: .reading, .init())
        check(s.act?.kind == .reading && s.act?.reading?.start.asleep == true, "asleep, a card in: it wakes and flies")
        // The logo: standing elsewhere, a look toward it and no second raven; with no raven
        // on the screen, the rune plays; never over a raven that flies on the screen.
        s = fresh(.noCard, home: .photos)
        s.logoTapped()
        check(s.act == nil && s.moment?.kind == .regard, "the logo clicked while it stands: it looks toward it")
        s = fresh(.settings)
        s.logoTapped()
        check(s.act?.kind == .logo, "a click on the logo, no raven on the screen: the rune plays")
        s.screenChanged(from: .settings, to: .noCard, .init())
        check(s.act == nil, "a new screen ends any play")
        s = fresh(.reading)
        s.logoTapped()
        check(s.act == nil, "a card being read: the logo stays the logo")
        // Rest: nothing moves, so nothing is drawn again.
        s = fresh(.noCard)
        check(!s.moving, "at rest, nothing is drawn again")
        s = fresh(.noCard, home: .photos)
        check(!s.moving, "on the inbox at rest, nothing is drawn again")
    }
}

/// `PTLMuninn --raven-trial`: the raven in a real window, on the Mac's own clock, as the app
/// draws it. How much of the processor the window takes at rest with a raven standing (it
/// should draw nothing), and how evenly the layer draws while a moment plays. Made-up
/// screens only: nothing is read, copied or ejected.
@MainActor
enum RavenTrial {
    static func run(seconds: Double) async -> Int32 {
        L10n.shared.remember = false
        Pacing.trial = true
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        app.appearance = NSAppearance(named: .darkAqua)
        let size = RootView.usual
        let window = NSWindow(contentRect: NSRect(x: 24, y: 60, width: size.width, height: size.height),
                              styleMask: [.titled], backing: .buffered, defer: false)
        window.title = "PTL Muninn, raven trial"
        window.appearance = NSAppearance(named: .darkAqua)
        window.isReleasedWhenClosed = false
        window.level = .floating
        func secs(_ t: timeval) -> Double { Double(t.tv_sec) + Double(t.tv_usec) / 1_000_000 }
        func cpuNow() -> Double {
            var usage = rusage()
            getrusage(RUSAGE_SELF, &usage)
            return secs(usage.ru_utime) + secs(usage.ru_stime)
        }
        func show(_ model: AppModel, _ stage: RavenStage) async {
            window.contentView = NSHostingView(rootView: RootView(model: model, fixed: size, stage: stage))
            window.orderFrontRegardless()
            let asked = CACurrentMediaTime()
            while !window.occlusionState.contains(.visible), CACurrentMediaTime() - asked < 3 {
                try? await Task.sleep(nanoseconds: 50_000_000)
            }
            // The new view says what it sees a moment later (an app in the background, as
            // the trial is, is not active): shown, as a window in front would be.
            try? await Task.sleep(nanoseconds: 300_000_000)
            stage.setShown(true)
            try? await Task.sleep(nanoseconds: 500_000_000)
        }
        func measure(_ name: String, for span: Double, _ during: () async -> Void = {}) async -> Bool {
            RavenMeter.paints = []
            RavenMeter.recording = true
            let cpu0 = cpuNow(), start = CACurrentMediaTime()
            await during()
            let left = span - (CACurrentMediaTime() - start)
            if left > 0 { try? await Task.sleep(nanoseconds: UInt64(left * 1_000_000_000)) }
            RavenMeter.recording = false
            let took = CACurrentMediaTime() - start
            let cpu = (cpuNow() - cpu0) / took * 100
            let gaps = zip(RavenMeter.paints.dropFirst(), RavenMeter.paints).map { ($0 - $1) * 1000 }.sorted()
            let usual = gaps.isEmpty ? 0 : gaps[gaps.count / 2]
            let late = gaps.filter { $0 > 25 }.count
            print(String(format: "%@: %d pictures of the raven in %.1f s (usually %.1f ms apart, %d gaps over 25 ms), "
                         + "%.2f %% of one processor.", name, RavenMeter.paints.count, took, usual, late, cpu))
            if let first = RavenMeter.paints.first, let last = RavenMeter.paints.last {
                print(String(format: "  drawn from %.2f s to %.2f s", first - start, last - start))
            }
            return true
        }

        let waiting = Snapshots.samples().first { $0.0 == "08-no-card" }!.1
        let done = Snapshots.samples().first { $0.0 == "17-done" }!.1
        let stage = RavenStage()
        stage.dice = Dice(seed: 3)
        stage.featherChance = 0

        await show(waiting, stage)
        _ = await measure("at rest, the raven waiting on the card", for: seconds)
        // The mouse comes near the raven and stays: its head turns, then nothing is drawn.
        if let rest = stage.restMuninn(stage.seen, screen: .noCard) {
            let head = Perches.head(rest.sprite.pose, mirrored: false)
            _ = await measure("the mouse brought near the raven, then left still", for: 3) {
                stage.cursorMoved(CGPoint(x: head.x - 50, y: head.y - 10))
            }
            _ = await measure("the mouse gone", for: 2) { stage.cursorMoved(nil) }
        }
        await show(done, stage)
        _ = await measure("at rest, the raven on the done screen's card", for: seconds)
        // The card ejected (as macOS would say it): the window's own change of screen, with
        // one eject the stage has not seen yet, sends the raven home into the logo.
        _ = await measure("the flight home into the logo", for: 2.6) {
            stage.ejectsSeen = done.ejected - 1
            done.overview = Snapshots.overview(cull: 486)
            done.screen = .noCard
        }
        // It rests in the logo, nothing drawn, then comes out to the inbox by itself.
        _ = await measure("resting in the logo", for: 2.0)
        _ = await measure("out of the logo to the inbox", for: 3.6)
        _ = await measure("at rest on the inbox", for: seconds)
        if let body = stage.tapTarget(stage.seen, screen: .noCard) {
            _ = await measure("a click: one hop along the inbox", for: 1.6) {
                stage.ravenTapped(at: CGPoint(x: body.maxX - 2, y: body.midY))
            }
        }
        _ = await measure("at rest after the hop", for: seconds)
        _ = await measure("the logo clicked while it stands", for: 1.8) { stage.logoTapped() }
        window.orderOut(nil)
        stage.setShown(false)
        _ = await measure("the window hidden", for: seconds / 2)
        window.close()
        return 0
    }
}
