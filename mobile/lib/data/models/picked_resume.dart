import 'dart:typed_data';

class PickedResume {
  const PickedResume({
    required this.name,
    required this.bytes,
    required this.contentType,
  });

  final String name;
  final Uint8List bytes;
  final String contentType;

  int get size => bytes.length;

  static const maxBytes = 10 * 1024 * 1024;

  static String? validate(String filename, int size) {
    final lower = filename.toLowerCase();
    if (!lower.endsWith('.pdf') && !lower.endsWith('.docx')) {
      return 'Choose a PDF or DOCX resume.';
    }
    if (size <= 0) return 'That file is empty. Choose another resume.';
    if (size > maxBytes) return 'Resumes must be 10 MB or smaller.';
    return null;
  }

  static String contentTypeFor(String filename) =>
      filename.toLowerCase().endsWith('.pdf')
      ? 'application/pdf'
      : 'application/vnd.openxmlformats-officedocument.wordprocessingml.document';
}
