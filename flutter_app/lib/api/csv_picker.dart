import 'package:file_picker/file_picker.dart';

class PickedFile {
  final String name;
  final List<int> bytes;
  const PickedFile(this.name, this.bytes);
}

/// Opens the phone's file chooser. A separate class so tests can replace it with a fake.
abstract class CsvPicker {
  Future<PickedFile?> pick();
}

class SystemCsvPicker implements CsvPicker {
  @override
  Future<PickedFile?> pick() async {
    final f = await FilePicker.pickFile(type: FileType.any);
    if (f == null) return null; // cancelled
    return PickedFile(f.name, await f.readAsBytes());
  }
}
