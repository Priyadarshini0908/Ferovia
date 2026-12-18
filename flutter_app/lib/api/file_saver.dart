import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';

/// Saves a file the user can find again (the system "Save as" sheet). A class so tests can replace it.
abstract class FileSaver {
  /// Returns where it was saved, or null if the user cancelled.
  Future<String?> save(String fileName, List<int> bytes, {String mimeType = 'application/pdf'});
}

class SystemFileSaver implements FileSaver {
  @override
  Future<String?> save(String fileName, List<int> bytes, {String mimeType = 'application/pdf'}) async {
    final uri = await FilePicker.saveFile(fileName: fileName, bytes: Uint8List.fromList(bytes), mimeType: mimeType);
    return uri?.toString();
  }
}
