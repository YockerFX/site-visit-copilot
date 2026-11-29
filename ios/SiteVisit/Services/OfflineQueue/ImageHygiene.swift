import Foundation
import ImageIO
import UniformTypeIdentifiers
import CoreGraphics

enum ImageHygieneError: Error, LocalizedError, Equatable {
    case appleDoubleFilenameRejected(String)
    case unreadableImageData
    case encodingFailed

    var errorDescription: String? {
        switch self {
        case .appleDoubleFilenameRejected(let name):
            return "Rejected AppleDouble file: \(name)"
        case .unreadableImageData:
            return "Photo could not be read. The file may be damaged. Take it again."
        case .encodingFailed:
            return "Photo could not be saved. Take it again."
        }
    }
}

enum ImageHygiene {
    static let maxDimension: CGFloat = 2048
    static let jpegCompressionQuality: CGFloat = 0.85

    static func validateFilename(_ filename: String) throws {
        let baseName = URL(fileURLWithPath: filename).lastPathComponent
        if baseName.hasPrefix("._") {
            throw ImageHygieneError.appleDoubleFilenameRejected(baseName)
        }
    }

    /// Strips EXIF/GPS/camera metadata by re-rendering the image and caps longest edge to 2048 px.
    static func sanitizeJPEG(data: Data, maxDimension: CGFloat = ImageHygiene.maxDimension) throws -> Data {
        guard let source = CGImageSourceCreateWithData(data as CFData, nil) else {
            throw ImageHygieneError.unreadableImageData
        }

        let options: [CFString: Any] = [
            kCGImageSourceCreateThumbnailFromImageAlways: true,
            kCGImageSourceShouldCacheImmediately: true,
            kCGImageSourceCreateThumbnailWithTransform: true,
            kCGImageSourceThumbnailMaxPixelSize: Int(maxDimension),
        ]

        guard let cgImage = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary)
            ?? CGImageSourceCreateImageAtIndex(source, 0, nil) else {
            throw ImageHygieneError.unreadableImageData
        }

        let destinationData = NSMutableData()
        guard let destination = CGImageDestinationCreateWithData(
            destinationData,
            UTType.jpeg.identifier as CFString,
            1,
            nil
        ) else {
            throw ImageHygieneError.encodingFailed
        }

        // A fresh CGImage carries zero EXIF/GPS/TIFF metadata; only pass compression quality.
        // Passing kCFNull dictionaries to CGImageDestinationAddImage breaks hardware JPEG encoding on iOS.
        let destinationProperties: [CFString: Any] = [
            kCGImageDestinationLossyCompressionQuality: jpegCompressionQuality,
        ]

        CGImageDestinationAddImage(destination, cgImage, destinationProperties as CFDictionary)
        guard CGImageDestinationFinalize(destination), destinationData.length > 100 else {
            throw ImageHygieneError.encodingFailed
        }

        return destinationData as Data
    }

    static func hasEXIFOrGPSMetadata(_ data: Data) -> Bool {
        guard let source = CGImageSourceCreateWithData(data as CFData, nil),
              let props = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any] else {
            return false
        }
        if let gps = props[kCGImagePropertyGPSDictionary] as? [String: Any], !gps.isEmpty {
            return true
        }
        if let exif = props[kCGImagePropertyExifDictionary] as? [String: Any] {
            let benignKeys: Set<String> = [
                kCGImagePropertyExifColorSpace as String,
                kCGImagePropertyExifPixelXDimension as String,
                kCGImagePropertyExifPixelYDimension as String,
            ]
            let sensitiveKeys = exif.keys.filter { !benignKeys.contains($0) }
            if !sensitiveKeys.isEmpty {
                return true
            }
        }
        return false
    }
}
