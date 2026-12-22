import 'dart:convert';

import 'package:flutter/foundation.dart';

import '../api/api_client.dart';
import '../api/file_saver.dart';
import '../models/batch.dart';
import '../models/lifecycle.dart';
import '../models/phase3.dart';
import 'samples_logic.dart';

/// One batch: its data, KPIs, readings (for the charts) and open alerts, plus the actions on them.
class BatchDetailController extends ChangeNotifier {
  final ApiClient api;
  final int batchId;
  Batch? batch;
  BatchKpis? kpis;
  List<Reading> readings = const [];
  List<AlertItem> alerts = const [];
  List<Sample> samples = const [];
  Lifecycle? lifecycle;
  Upstream? upstream;
  Downstream? downstream;
  Trace? trace;
  final Map<int, Uint8List> signatures = {}; // sample id -> the verifier's drawn signature (PNG)
  String? sampleError;
  bool reportBusy = false;
  bool loading = true;
  String? error;
  String? readingError;
  bool busy = false;

  BatchDetailController(this.api, this.batchId);

  Future<void> load() async {
    error = null;
    if (batch == null) loading = true;
    notifyListeners();
    try {
      final j = await api.get('api/batches/$batchId/', fallback: 'Failed to load batch.');
      batch = Batch.fromJson(j as Map<String, dynamic>);
    } on ApiException catch (e) {
      error = e.message;
      loading = false;
      notifyListeners();
      return;
    }
    // the rest is best effort: a missing KPI must not hide the batch
    await Future.wait([_kpis(), _readings(), _alerts(), _samples(), _lifecycle()]);
    loading = false;
    notifyListeners();
  }

  /// Stepper, upstream checklist, downstream cascade and traceability. Best effort like the rest: an older server simply has none.
  Future<void> _lifecycle() async {
    Future<dynamic> g(String p) async {
      try {
        return await api.get('api/batches/$batchId/$p');
      } catch (_) {
        return null;
      }
    }

    final r = await Future.wait([g('lifecycle/'), g('upstream/'), g('downstream/'), g('trace/')]);
    if (r[0] is Map) lifecycle = Lifecycle.fromJson((r[0] as Map).cast<String, dynamic>());
    if (r[1] is Map) upstream = Upstream.fromJson((r[1] as Map).cast<String, dynamic>());
    if (r[2] is Map) downstream = Downstream.fromJson((r[2] as Map).cast<String, dynamic>());
    if (r[3] is Map) trace = Trace.fromJson((r[3] as Map).cast<String, dynamic>());
  }

  /// One write (upstream record, downstream step, product QC, sample rejection). Returns the server's reason on failure, else null.
  Future<String?> _write(Future<dynamic> Function() call, String fallback) async {
    busy = true;
    notifyListeners();
    try {
      await call();
      await load();
      return null;
    } on ApiException catch (e) {
      return e.message;
    } finally {
      busy = false;
      notifyListeners();
    }
  }

  /// The id of the batch with exactly this code (for "parent batch" of a seed train), or null.
  Future<int?> findBatchId(String code) async {
    try {
      final j = await api.get('api/batches/', query: {'search': code}) as Map<String, dynamic>;
      for (final e in ((j['results'] as List?) ?? const []).whereType<Map>()) {
        if ('${e['batch_code']}'.toLowerCase() == code.toLowerCase()) return (e['id'] as num).toInt();
      }
    } catch (_) {}
    return null;
  }

  Future<String?> saveUpstream(String name, Map<String, dynamic> body) =>
      _write(() => api.put('api/batches/$batchId/upstream/$name/', body: body, fallback: 'Could not save the record.'), 'Could not save the record.');

  Future<String?> saveStep(String kind, double input, double output, {String note = ''}) => _write(
      () => api.put('api/batches/$batchId/downstream/$kind/', body: {'input_g': input, 'output_g': output, if (note.isNotEmpty) 'note': note}, fallback: 'Could not save the step.'),
      'Could not save the step.');

  Future<String?> saveProductQc(double purity, double potency, String unit, {String notes = ''}) => _write(
      () => api.put('api/batches/$batchId/product-qc/',
          body: {'purity_pct': purity, 'potency_value': potency, if (unit.isNotEmpty) 'potency_unit': unit, if (notes.isNotEmpty) 'notes': notes}, fallback: 'Could not save the product QC.'),
      'Could not save the product QC.');

  Future<String?> rejectSample(int id, String reason) =>
      _write(() => api.post('api/batches/$batchId/samples/$id/reject/', body: {'reason': reason}, fallback: 'Could not reject the sample.'), 'Could not reject the sample.');

  Future<void> _kpis() async {
    try {
      kpis = BatchKpis.fromJson(await api.get('api/batches/$batchId/kpis/') as Map<String, dynamic>);
    } catch (_) {}
  }

  Future<void> _readings() async {
    try {
      final j = await api.get('api/batches/$batchId/readings/') as Map<String, dynamic>;
      readings = ((j['results'] as List?) ?? const [])
          .whereType<Map>()
          .map((e) => Reading.fromJson(e.cast<String, dynamic>()))
          .toList()
        ..sort((a, b) => a.timeH.compareTo(b.timeH));
    } catch (_) {}
  }

  Future<void> _alerts() async {
    try {
      final j = await api.get('api/alerts/', query: {'batch': '$batchId', 'state': 'open'}) as Map<String, dynamic>;
      alerts = ((j['results'] as List?) ?? const [])
          .whereType<Map>()
          .map((e) => AlertItem.fromJson(e.cast<String, dynamic>()))
          .toList();
    } catch (_) {}
  }

  Future<void> _samples() async {
    try {
      final j = await api.get('api/batches/$batchId/samples/') as Map<String, dynamic>;
      samples = ((j['results'] as List?) ?? const [])
          .whereType<Map>()
          .map((e) => Sample.fromJson(e.cast<String, dynamic>()))
          .toList()
        ..sort((a, b) => a.timeH.compareTo(b.timeH));
    } catch (_) {}
    // the drawn signature of whoever verified a sample (only where that person saved one)
    for (final s in samples.where((s) => s.qcVerified && !signatures.containsKey(s.id))) {
      try {
        final j = await api.get('api/batches/$batchId/samples/${s.id}/signature/') as Map<String, dynamic>;
        final img = j['image'] as String?;
        if (img != null) {
          final bytes = base64Decode(img.substring(img.indexOf(',') + 1));
          if (isUsableSignature(bytes)) signatures[s.id] = bytes;
        }
      } catch (_) {}
    }
  }

  /// Adds (or, with [sampleId], edits) a sample. Returns true when saved; otherwise [sampleError] says why.
  Future<bool> saveSample(Map<String, String> values, {int? sampleId}) async {
    final check = validateSample(values, forEdit: sampleId != null);
    if (check.error != null) {
      sampleError = check.error;
      notifyListeners();
      return false;
    }
    busy = true;
    sampleError = null;
    notifyListeners();
    try {
      if (sampleId == null) {
        await api.post('api/batches/$batchId/samples/', body: check.body, fallback: 'Could not add the sample.');
      } else {
        await api.patch('api/batches/$batchId/samples/$sampleId/', body: check.body, fallback: 'Could not save the sample.');
      }
      await load();
      return true;
    } on ApiException catch (e) {
      sampleError = e.message;
      return false;
    } finally {
      busy = false;
      notifyListeners();
    }
  }

  Future<String?> deleteSample(int id) async {
    try {
      await api.delete('api/batches/$batchId/samples/$id/', fallback: 'Could not delete the sample.');
      await load();
      return null;
    } on ApiException catch (e) {
      return e.message;
    }
  }

  /// QC sign-off of one sample (needs qc.verify). Returns an error text or null.
  Future<String?> verifySample(int id) async {
    try {
      await api.post('api/batches/$batchId/samples/$id/verify/', fallback: 'Could not verify the sample.');
      await load();
      return null;
    } on ApiException catch (e) {
      return e.message;
    }
  }

  /// "Ferovia_<batch_code>_report.pdf": only letters, digits, dot, dash and underscore survive (the code is user text).
  static String reportFileName(String batchCode) {
    final safe = batchCode.replaceAll(RegExp(r'[^A-Za-z0-9._-]+'), '_').replaceAll(RegExp(r'^_+|_+$'), '');
    return 'Ferovia_${safe.isEmpty ? 'batch' : safe}_report.pdf';
  }

  /// Downloads the PDF report and lets the user save it. Returns a message (and whether it is an error).
  Future<(String, bool)> downloadReport(FileSaver saver) async {
    reportBusy = true;
    notifyListeners();
    try {
      final bytes = await api.getBytes('api/batches/$batchId/report.pdf', fallback: 'Could not create the report.');
      final where = await saver.save(reportFileName(batch?.batchCode ?? ''), bytes);
      return where == null ? ('Report not saved.', true) : ('Report saved.', false);
    } on ApiException catch (e) {
      return (e.message, true);
    } finally {
      reportBusy = false;
      notifyListeners();
    }
  }

  /// Checks one manual reading the same way the Kotlin app does. Returns an error text, or null when fine.
  static String? validateReading(Map<String, String> v) {
    const ranges = {
      'time_h': (0.0, 5000.0, 'Time (h)'),
      'temperature_c': (-10.0, 120.0, 'Temperature'),
      'ph': (0.0, 14.0, 'pH'),
      'do_pct': (0.0, 100.0, 'Dissolved oxygen'),
    };
    for (final e in ranges.entries) {
      final raw = (v[e.key] ?? '').trim().replaceAll(',', '.');
      final n = double.tryParse(raw);
      if (n == null) return '${e.value.$3} must be a number.';
      if (n < e.value.$1 || n > e.value.$2) {
        return '${e.value.$3} must be between ${e.value.$1.toStringAsFixed(0)} and ${e.value.$2.toStringAsFixed(0)}.';
      }
    }
    return null;
  }

  Future<bool> addReading(Map<String, String> v) async {
    final problem = validateReading(v);
    if (problem != null) {
      readingError = problem;
      notifyListeners();
      return false;
    }
    double n(String k) => double.parse(v[k]!.trim().replaceAll(',', '.'));
    busy = true;
    readingError = null;
    notifyListeners();
    try {
      await api.post('api/batches/$batchId/readings/',
          body: {'time_h': n('time_h'), 'temperature_c': n('temperature_c'), 'ph': n('ph'), 'do_pct': n('do_pct')},
          fallback: 'Could not add the reading.');
      await load();
      return true;
    } on ApiException catch (e) {
      readingError = e.message;
      return false;
    } finally {
      busy = false;
      notifyListeners();
    }
  }

  /// Returns how many rows were imported, or throws [ApiException].
  Future<int> importReadingsCsv(List<int> bytes, String filename) async {
    busy = true;
    readingError = null;
    notifyListeners();
    try {
      final j = await api.postFile('api/batches/$batchId/readings/import-csv/', bytes, filename,
          fallback: 'Could not import the CSV file.');
      await load();
      return ((j as Map?)?['created_count'] as num?)?.toInt() ?? 0;
    } on ApiException catch (e) {
      readingError = e.message;
      rethrow;
    } finally {
      busy = false;
      notifyListeners();
    }
  }

  /// Sample times a "check data" warning points at: the Process tab highlights those samples and scrolls to the first one.
  List<double> focusTimes = const [];
  void focusSamples(List<double> times) {
    focusTimes = times;
    notifyListeners();
  }

  Future<String?> setStatus(String status, {String? reason}) async {
    busy = true;
    notifyListeners();
    try {
      await api.patch('api/batches/$batchId/', body: {'status': status, if (reason != null) 'reason': reason}, fallback: 'Could not change the status.');
      await load();
      return null;
    } on ApiException catch (e) {
      return e.message;
    } finally {
      busy = false;
      notifyListeners();
    }
  }
}
