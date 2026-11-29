import Foundation

enum APIEndpoints {
    static func health(baseURL: URL) -> URL {
        baseURL.appendingPathComponent("api/health")
    }

    static func visits(baseURL: URL) -> URL {
        baseURL.appendingPathComponent("api/visits")
    }

    static func checklistY(baseURL: URL, visitId: String) -> URL {
        baseURL.appendingPathComponent("api/visits/\(visitId)/checklist-y")
    }

    static func readiness(baseURL: URL, visitId: String) -> URL {
        baseURL.appendingPathComponent("api/visits/\(visitId)/readiness")
    }

    static func processVisit(baseURL: URL, visitId: String) -> URL {
        baseURL.appendingPathComponent("api/visits/\(visitId)/process")
    }

    static func voiceNote(baseURL: URL, visitId: String, deferRecompute: Bool = false) -> URL {
        let url = baseURL.appendingPathComponent("api/visits/\(visitId)/voice-note")
        guard deferRecompute, var components = URLComponents(url: url, resolvingAgainstBaseURL: false) else {
            return url
        }
        components.queryItems = [URLQueryItem(name: "defer_recompute", value: "true")]
        return components.url ?? url
    }

    static func photoBytes(baseURL: URL, visitId: String, photoId: String) -> URL {
        baseURL.appendingPathComponent("api/visits/\(visitId)/photos/\(photoId)")
    }

    static func packet(baseURL: URL, visitId: String, jobTypes: [JobType]) -> URL {
        let url = baseURL.appendingPathComponent("api/visits/\(visitId)/packet")
        guard !jobTypes.isEmpty, var components = URLComponents(url: url, resolvingAgainstBaseURL: false) else {
            return url
        }
        components.queryItems = [
            URLQueryItem(name: "job_types", value: jobTypes.map(\.rawValue).joined(separator: ","))
        ]
        return components.url ?? url
    }

    static func syncBatch(baseURL: URL, visitId: String) -> URL {
        baseURL.appendingPathComponent("api/visits/\(visitId)/sync")
    }

    static func followUps(baseURL: URL, visitId: String) -> URL {
        baseURL.appendingPathComponent("api/visits/\(visitId)/followups")
    }

    static func flagPatch(baseURL: URL, visitId: String, flagId: String) -> URL {
        baseURL.appendingPathComponent("api/visits/\(visitId)/flags/\(flagId)")
    }

    static func itemPatch(baseURL: URL, visitId: String, itemId: String) -> URL {
        baseURL.appendingPathComponent("api/visits/\(visitId)/items/\(itemId)")
    }

    static func submitVisit(baseURL: URL, visitId: String) -> URL {
        baseURL.appendingPathComponent("api/visits/\(visitId)/submit")
    }

    static func uploadPhoto(baseURL: URL, visitId: String, deferRecompute: Bool = false) -> URL {
        let url = baseURL.appendingPathComponent("api/visits/\(visitId)/photos")
        guard deferRecompute, var components = URLComponents(url: url, resolvingAgainstBaseURL: false) else {
            return url
        }
        components.queryItems = [URLQueryItem(name: "defer_recompute", value: "true")]
        return components.url ?? url
    }
}
