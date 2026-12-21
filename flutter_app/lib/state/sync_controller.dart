import 'dart:async';

import 'package:flutter/foundation.dart';

import '../api/api_client.dart';
import '../config.dart';

/// Polls GET api/sync/ every 5 seconds (same as the web and the Kotlin app). When the token changes it calls the
/// listeners' refresh callbacks, so a change made on the web shows up here without pulling to refresh.
class SyncController extends ChangeNotifier {
  final ApiClient api;
  final Duration interval;
  Timer? _timer;
  String? _etag;
  String? _token;
  bool online = true;
  DateTime? syncedAt;
  final List<VoidCallback> _onChange = [];
  bool _busy = false;

  SyncController(this.api, {this.interval = kSyncInterval});

  void addOnChange(VoidCallback cb) => _onChange.add(cb);
  void removeOnChange(VoidCallback cb) => _onChange.remove(cb);

  void start() {
    if (_timer != null) return;
    _timer = Timer.periodic(interval, (_) => tick());
    tick(); // ask at once: the chip must not say "Connecting" for a whole interval
  }

  void stop() {
    _timer?.cancel();
    _timer = null;
  }

  Future<void> tick() async {
    if (_busy) return;
    _busy = true;
    try {
      final r = await api.sync(_etag);
      online = true;
      syncedAt = DateTime.now();
      _etag = r.etag;
      if (r.token != null) {
        final changed = _token != null && r.token != _token;
        _token = r.token;
        if (changed) {
          for (final cb in List.of(_onChange)) {
            cb();
          }
        }
      }
    } on ApiException catch (e) {
      if (e.statusCode != null) {
        // The server answered, just not with a sync token (an old server without /api/sync/, an auth hiccup): it is reachable, so
        // show it as connected instead of "Connecting" for ever. Screens still refresh on pull.
        online = true;
        syncedAt ??= DateTime.now();
      } else {
        online = false; // no answer at all: timeout or no network (the client reports these without a status code)
      }
    } catch (_) {
      online = false;
    } finally {
      _busy = false;
      notifyListeners();
    }
  }

  @override
  void dispose() {
    stop();
    super.dispose();
  }
}
