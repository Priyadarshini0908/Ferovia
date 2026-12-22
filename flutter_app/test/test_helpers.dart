import 'dart:convert';

import 'package:ferovia_flutter/api/api_client.dart';
import 'package:ferovia_flutter/api/token_store.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

Map<String, dynamic> userJson({
  String role = 'employee',
  String designation = 'Engineer',
  List<String> permissions = const ['batch.view', 'batch.create'],
  bool mustChange = false,
}) =>
    {
      'id': 7,
      'email': 'engineer@ferovia.local',
      'full_name': 'Tomas Weber',
      'role': role,
      'designation': designation,
      'permissions': permissions,
      'must_change_password': mustChange,
    };

Map<String, dynamic> dashboardJson() => {
      'total_batches': 12,
      'active_batches': 4,
      'completed_batches': 6,
      'status_breakdown': {'planned': 1, 'active': 4, 'completed': 6, 'aborted': 1},
      'temperature_trend': [
        {'batch_code': 'B1', 'target_temperature': 30, 'current_temperature': 30.4},
        {'batch_code': 'B2', 'target_temperature': 32, 'current_temperature': 31.5},
      ],
      'ph_trend': [
        {'batch_code': 'B1', 'target_ph': 5.5, 'current_ph': 5.6},
      ],
      'yield_trend': [
        {'batch_code': 'B1', 'product_yield': 20.1, 'biomass_concentration': 8.2},
      ],
    };

Map<String, dynamic> analyticsJson() => {
      'variable': 'product_g_l',
      'organisms': [
        {
          'organism': 'Saccharomyces cerevisiae',
          'summary': {
            'titre': {'mean': 41.2, 'n': 3},
            'mean_abs_dev_temperature': {'mean': 0.35, 'n': 3},
            'mean_abs_dev_ph': {'mean': 0.08, 'n': 3},
          },
        },
      ],
    };

/// A realistic signature: 160 x 60 px, dark ink on transparent (what the signature pad saves).
const signaturePng = 'iVBORw0KGgoAAAANSUhEUgAAAKAAAAA8CAYAAADha7EVAAABp0lEQVR4nO2WwXXDMAzFfO+xi2T/5doRYluUQOnjgFtiAaSen6+f388lQoELSDa4gGSDC0g2uIBkgwtINriAZIMLSDa4gGSDC0g2uIBkgwtINriAZIMLSDa4gGSDC0g2uIBkgwtINriAZIMLSDa4gC/8fYH2m913fCMtN7KY3ZdkX9ML+PTy7bakt31HNtKi38Srf0/zxvfoRlq2asg7LGikcZdL+NiRFq4cbucFVbkd10hLVw+144JqnY5q7CLeYhidFpPS2EG83VA2cTii8Rr5c4H0zLOpD/eV51KXsKzxqnhI0+UQ5xGXgjxv+MyVAb6R9j+3fJarAo74Xrn5/NP7Sp+/IqDD5UtpvK7b90Fdlt5SIn+0W22pbz9JWmqTtJ0+1IYRG65LeqTCrHWcttI4ajOO57Xo5XW6SlXSEmoTSM3lgZ+i6itP0mOHOxMqIV71f1lfNnA2YcHT4SvW1eTX8T6wTNGwQeSOFlZtTtkHs04OAXwJ7TZ8fL+K1bY8zyGLhdgAAAAASUVORK5CYII=';
const tinyPng = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==';

http.Response jsonResponse(Object body, [int status = 200]) =>
    http.Response(jsonEncode(body), status, headers: {'content-type': 'application/json'});

List<Map<String, dynamic>> _allBatches() => [
      {
        'id': 1, 'batch_code': 'B-100', 'name': 'Yeast run', 'organism': 'Saccharomyces cerevisiae', 'status': 'active',
        'volume_liters': 50, 'target_temperature': 30, 'current_temperature': 30.4, 'target_ph': 5.5, 'current_ph': 5.6,
        'dissolved_oxygen': 40, 'biomass_concentration': 8.2, 'product_yield': 20.1, 'substrate_concentration': 12,
      },
      {
        'id': 2, 'batch_code': 'B-200', 'name': 'E. coli pilot', 'organism': 'Escherichia coli', 'status': 'planned',
        'volume_liters': 10, 'target_temperature': 37, 'current_temperature': 37, 'target_ph': 7, 'current_ph': 7,
      },
      {
        'id': 3, 'batch_code': 'B-300', 'name': 'Old run', 'organism': 'Escherichia coli', 'status': 'completed',
        'volume_liters': 10, 'target_temperature': 37, 'current_temperature': 37, 'target_ph': 7, 'current_ph': 7,
      },
    ];

/// A fake backend. Records every request so tests can check what was sent.
class FakeBackend {
  final List<http.Request> requests = [];
  Map<String, dynamic> user = userJson();
  bool loginOk = true;
  bool mustChange = false;
  bool noAlerts = false;
  bool noReadings = false;
  bool reportFails = false;
  String syncMode = 'ok'; // 'ok' | 'no-token' (server answers 404 to /api/sync/) | 'down' (no answer at all)
  Map<String, dynamic>? kpisBody; // overrides the default KPI answer
  // ---- lifecycle (upstream records, downstream cascade, traceability)
  String? batch1Status; // overrides B-100's status (planned, prepared, active, completed, downstream, released ...)
  /// Extra planned batches (ids 100 and up), to check that long lists stay tidy.
  int extraBatches = 0;

  /// Makes the stored QC signature a 1-pixel image (as a broken or blank upload would be).
  bool tinySignature = false;
  /// Replaces the three built-in batches (used by the screenshot harness to show the six-batch demo set).
  List<Map<String, dynamic>>? batchesOverride;
  List<Map<String, dynamic>> _batches() => batchesOverride ?? [
        for (final b in _allBatches()) b['id'] == 1 && batch1Status != null ? {...b, 'status': batch1Status} : b,
        for (var i = 0; i < extraBatches; i++)
          {'id': 100 + i, 'batch_code': 'X-${100 + i}', 'name': 'Extra run $i', 'organism': 'Escherichia coli', 'status': 'planned',
           'volume_liters': 10, 'target_temperature': 37, 'current_temperature': 37, 'target_ph': 7, 'current_ph': 7},
      ];
  bool upstreamEditable = true;
  List<String> upstreamMissing = []; // empty = the checklist is complete
  String? writeError; // makes every upstream/downstream/product-qc/reject write answer 400 with this reason
  bool releaseReady = false;
  List<String> releaseBlockers = ['2 sample(s) neither QC verified nor rejected with a reason (t = 0 h, 6 h)', 'downstream step(s) not recorded: Purification, Formulation and packaging', 'final product QC (purity, potency) not entered'];
  Map<String, dynamic>? productQc;
  final List<Map<String, dynamic>> dsSteps = [
    {'kind': 'harvest', 'label': 'Harvest', 'recorded': true, 'input_g': 1000.0, 'output_g': 950.0, 'yield_pct': 95.0, 'operator': 'Daniel Okafor', 'recorded_at': '2026-12-19T10:00:00Z'},
    {'kind': 'separation', 'label': 'Separation', 'recorded': false},
    {'kind': 'purification', 'label': 'Purification', 'recorded': false},
    {'kind': 'formulation', 'label': 'Formulation and packaging', 'recorded': false},
  ];
  List<Map<String, dynamic>> certs = [
    {'id': 1, 'user': 7, 'kind': 'training', 'name': 'Aseptic technique', 'issuer': 'QC dept', 'valid_until': '2099-01-01', 'days_left': 5000, 'expired': false, 'state': 'valid'},
    {'id': 2, 'user': 7, 'kind': 'certification', 'name': 'Autoclave licence', 'issuer': 'Safety', 'valid_until': '2020-01-01', 'days_left': -2000, 'expired': true, 'state': 'expired'},
  ];
  List<Map<String, dynamic>> activityRows = [
    {'id': 1, 'action': 'report_generated', 'text': 'Generated the report of B-100', 'at': '2026-12-18T10:00:00Z'},
  ];
  Map<String, dynamic>? signature; // {'image': dataUrl}
  String? lastSignatureBody;
  int signatureStatus = 200;
  List<Map<String, dynamic>> accounts = [
    {'id': 7, 'email': 'engineer@ferovia.local', 'full_name': 'Tomas Weber', 'role': 'admin', 'designation': '', 'designation_id': null, 'employee_id': 'E-7', 'is_active': true},
    {'id': 8, 'email': 'operator@ferovia.local', 'full_name': 'Daniel Okafor', 'role': 'employee', 'designation': 'Process Operator', 'designation_id': 2, 'employee_id': '', 'is_active': true},
  ];
  List<Map<String, dynamic>> designationRows = [
    {'id': 1, 'name': 'QC Analyst', 'permissions': ['batch.view', 'qc.verify']},
    {'id': 2, 'name': 'Process Operator', 'permissions': ['batch.view', 'batch.operate']},
  ];
  List<Map<String, dynamic>> samples = [
    {'id': 21, 'time_h': 0, 'biomass_g_l': 1.0, 'biomass_value': 1.0, 'substrate_g_l': 25, 'product_g_l': 0, 'qc_verified': false},
    {'id': 22, 'time_h': 6, 'biomass_g_l': 3.2, 'biomass_value': 3.2, 'substrate_g_l': 15, 'product_g_l': 4, 'qc_verified': true, 'qc_verified_by': 'Q. Analyst'},
  ];
  List<Map<String, dynamic>> alerts = [
    {'id': 11, 'batch_code': 'B-100', 'severity': 'critical', 'title': 'Temperature too high', 'message': '33 C is above the limit',
     'recommendation': 'Check cooling', 'is_read': false, 'state': 'open', 'occurrences': 3},
    {'id': 12, 'batch_code': 'B-100', 'severity': 'warning', 'title': 'pH drifting', 'message': '', 'is_read': true, 'state': 'open'},
  ];
  final List<Map<String, dynamic>> readings = [
    {'time_h': 0, 'temperature_c': 30, 'ph': 5.5, 'do_pct': 60, 'source': 'manual'},
    {'time_h': 1, 'temperature_c': 30.5, 'ph': 5.6, 'do_pct': 55, 'source': 'manual'},
    {'time_h': 2, 'temperature_c': 31, 'ph': 5.7, 'do_pct': 50, 'source': 'csv'},
  ];

  List<http.Request> where(bool Function(http.Request) f) => requests.where(f).toList();
  List<http.Request> posts(String suffix) =>
      requests.where((r) => r.method == 'POST' && r.url.path.endsWith(suffix)).toList();

  http.Client get client => MockClient((req) async {
        requests.add(req);
        final path = req.url.path;
        final q = req.url.queryParameters;
        if (path.endsWith('/auth/login/')) {
          if (!loginOk) return jsonResponse({'detail': 'No active account found with the given credentials'}, 401);
          return jsonResponse({'user': {...user, 'must_change_password': mustChange}, 'access': 'acc1', 'refresh': 'ref1'});
        }
        if (path.endsWith('/auth/profile/')) return jsonResponse({...user, 'must_change_password': false});
        if (path.endsWith('/auth/certifications/')) {
          if (req.method == 'POST') {
            final body = jsonDecode(req.body) as Map<String, dynamic>;
            if ((body['name'] as String?)?.isEmpty ?? true) return jsonResponse({'name': ['This field may not be blank.']}, 400);
            certs.add({'id': 50 + certs.length, ...body, 'expired': false, 'state': 'valid'});
            return jsonResponse(certs.last, 201);
          }
          return jsonResponse({'count': certs.length, 'results': certs});
        }
        final mc = RegExp(r'/auth/certifications/(\d+)/').firstMatch(path);
        if (mc != null && req.method == 'DELETE') {
          certs.removeWhere((c) => c['id'] == int.parse(mc.group(1)!));
          return http.Response('', 204);
        }
        if (path.endsWith('/auth/activity/')) return jsonResponse({'count': activityRows.length, 'results': activityRows});
        if (path.endsWith('/auth/stats/')) {
          return jsonResponse({'batches': 3, 'samples': 5, 'samples_verified': 2, 'alerts_handled': 4, 'reports': 6, 'since': '2026-12-01T00:00:00Z'});
        }
        if (path.endsWith('/auth/signature/')) {
          if (req.method == 'PUT') {
            if (signatureStatus != 200) return jsonResponse({'image': ['The signature must be a PNG image.']}, 400);
            lastSignatureBody = req.body;
            signature = {'image': (jsonDecode(req.body) as Map<String, dynamic>)['image']};
            return jsonResponse({'has_signature': true, ...signature!});
          }
          if (req.method == 'DELETE') {
            signature = null;
            return http.Response('', 204);
          }
          return jsonResponse({'has_signature': signature != null, 'image': signature?['image']});
        }
        if (path.endsWith('/auth/permissions/')) {
          return jsonResponse({'results': [
            {'code': 'batch.view', 'label': 'View the dashboard, batches, samples, KPIs and alerts'},
            {'code': 'qc.verify', 'label': 'Mark lab results QC verified'},
            {'code': 'batch.operate', 'label': 'Start, pause and abort batches'},
          ]});
        }
        if (path.endsWith('/auth/designations/')) {
          if (req.method == 'POST') {
            final body = jsonDecode(req.body) as Map<String, dynamic>;
            designationRows.add({'id': 9, ...body});
            return jsonResponse(designationRows.last, 201);
          }
          return jsonResponse(designationRows);
        }
        final md = RegExp(r'/auth/designations/(\d+)/').firstMatch(path);
        if (md != null && req.method == 'PATCH') {
          final row = designationRows.firstWhere((d) => d['id'] == int.parse(md.group(1)!));
          row.addAll(jsonDecode(req.body) as Map<String, dynamic>);
          return jsonResponse(row);
        }
        if (path.endsWith('/auth/users/')) {
          if (req.method == 'POST') {
            final body = jsonDecode(req.body) as Map<String, dynamic>;
            if (body['email'] == 'operator@ferovia.local') return jsonResponse({'email': ['user with this email address already exists.']}, 400);
            accounts.add({'id': 20, 'role': 'employee', 'designation': '', 'is_active': true, ...body});
            return jsonResponse({...accounts.last, 'temporary_password': 'Tmp-Pass-123'}, 201);
          }
          return jsonResponse({'count': accounts.length, 'results': accounts});
        }
        final mu = RegExp(r'/auth/users/(\d+)/(reset-password/)?$').firstMatch(path);
        if (mu != null) {
          final acc = accounts.firstWhere((a) => a['id'] == int.parse(mu.group(1)!));
          if (mu.group(2) != null) return jsonResponse({...acc, 'temporary_password': 'Reset-Pass-456'});
          if (req.method == 'PATCH') acc.addAll(jsonDecode(req.body) as Map<String, dynamic>);
          return jsonResponse(acc);
        }
        if (path.endsWith('/auth/change-password/')) return jsonResponse({'detail': 'Password updated.'});
        if (path.endsWith('/auth/logout/')) return jsonResponse({'detail': 'Logged out.'});
        if (path.endsWith('/dashboard/summary/')) return jsonResponse(dashboardJson());
        if (path.endsWith('/dashboard/analytics/')) return jsonResponse(analyticsJson());
        if (path.endsWith('/api/sync/')) {
          if (syncMode == 'down') throw http.ClientException('connection refused');
          if (syncMode == 'no-token') return jsonResponse({'detail': 'Not found.'}, 404);
          return jsonResponse({'token': 't1'}, 200);
        }
        if (path.endsWith('/api/batches/') && req.method == 'POST') {
          final body = jsonDecode(req.body) as Map<String, dynamic>;
          if (body['batch_code'] == 'DUP') return jsonResponse({'batch_code': ['A batch with this code already exists.']}, 400);
          return jsonResponse({'id': 99, ...body}, 201);
        }
        if (RegExp(r'/api/organisms/\d+/$').hasMatch(path) && req.method == 'PATCH') return jsonResponse({'id': 1, ...(jsonDecode(req.body) as Map<String, dynamic>)});
        if (path.endsWith('/organisms/')) {
          return jsonResponse({'count': 2, 'results': [
            {'id': 1, 'name': 'Saccharomyces cerevisiae', 't_min': 20, 't_opt': 30, 't_max': 40, 'ph_min': 3.5, 'ph_opt': 5.0, 'ph_max': 7.0, 'do_min': 20,
             'mu_max': 0.45, 'ks': 2.5, 'gdcw_per_od': 0.4},
            {'id': 2, 'name': 'Escherichia coli', 't_min': 15, 't_opt': 37, 't_max': 45, 'ph_min': 6.0, 'ph_opt': 7.0, 'ph_max': 8.0, 'do_min': 30,
             'mu_max': 0.9, 'ks': 0.1, 'gdcw_per_od': 0.35},
          ]});
        }
        if (path.endsWith('/digital-twin/v2/presets/')) {
          return jsonResponse({'presets': [
            {'key': 'yeast', 'label': 'Yeast', 'organism': 'S. cerevisiae', 'description': '', 'params': {'mu_opt': 0.4, 'ks': 1.5, 'y_xs': 0.45, 'alpha': 0.3, 's0': 100, 'x0': 0.5, 'duration_hours': 30, 'dt': 0.5}},
          ]});
        }
        if (path.endsWith('/digital-twin/v2/simulate/')) {
          final body = jsonDecode(req.body) as Map<String, dynamic>;
          return jsonResponse({
            'time_hours': [0, 12, 24], 'biomass_X': [1, 5, 9], 'substrate_S': [25, 10, 1], 'product_P': [0, 3, 7],
            'summary': {'titre': 7.0, 'productivity': 0.29, 'yp_s': 0.29, 'peak_growth_rate': body['mu_opt'], 'time_to_95pct_substrate_h': 22.5},
          });
        }
        if (path.endsWith('/ml/predict/')) {
          return jsonResponse({
            'predictions': {'titre_g_l': 41.2, 'titre_range_g_l': [38.0, 44.1], 'yp_s_g_g': 0.43, 'yp_s_range_g_g': [0.4, 0.46]},
            'anomaly': {'is_anomaly': false, 'score': 0.1, 'threshold': -0.1},
            'notes': ['The model is a surrogate of the Kinetic Simulator.'],
          });
        }
        if (path.endsWith('/afie/evaluate/')) {
          final body = jsonDecode(req.body) as Map<String, dynamic>;
          final hot = (body['current_temperature'] as num) > 33;
          return jsonResponse({
            'overall_status': hot ? 'critical' : 'nominal', 'findings_count': hot ? 1 : 0,
            'findings': hot ? [{'severity': 'critical', 'category': 'temperature', 'title': 'Temperature too high', 'message': 'Above the limit', 'recommendation': 'Cool the vessel'}] : [],
          });
        }
        if (path.endsWith('/ai/recommend/')) {
          return jsonResponse({'source': 'fallback', 'model': '', 'risk_level': 'medium', 'predicted_yield_gain_pct': 4.5, 'summary': 'Slightly warm.', 'recommendations': ['Lower the temperature by 1 C']});
        }
        if (path.endsWith('/api/batches/')) {
          var list = _batches();
          final search = (q['search'] ?? '').toLowerCase();
          if (search.isNotEmpty) {
            list = list.where((b) => '${b['batch_code']} ${b['name']} ${b['organism']}'.toLowerCase().contains(search)).toList();
          }
          if ((q['status'] ?? '').isNotEmpty) list = list.where((b) => b['status'] == q['status']).toList();
          if ((q['organism'] ?? '').isNotEmpty) list = list.where((b) => '${b['organism']}'.toLowerCase().contains(q['organism']!.toLowerCase())).toList();
          if (q['mine'] == 'true') list = list.take(1).toList();
          return jsonResponse({'count': list.length, 'next': null, 'previous': null, 'results': list});
        }
        final m = RegExp(r'/api/batches/(\d+)/(.*)$').firstMatch(path);
        if (m != null) {
          final id = int.parse(m.group(1)!);
          final rest = m.group(2)!;
          final b = _batches().firstWhere((e) => e['id'] == id, orElse: () => {});
          if (rest.isEmpty) {
            if (req.method == 'PATCH') {
              final body = jsonDecode(req.body) as Map<String, dynamic>;
              return jsonResponse({...b, ...body});
            }
            return jsonResponse(b);
          }
          const stepper = [
            {'status': 'planned', 'label': 'Planned'}, {'status': 'prepared', 'label': 'Prepared'}, {'status': 'active', 'label': 'Running'},
            {'status': 'completed', 'label': 'Completed'}, {'status': 'downstream', 'label': 'Downstream'}, {'status': 'released', 'label': 'Released'},
          ];
          if (rest == 'lifecycle/') {
            final st = b['status'] as String;
            final gaps = upstreamMissing;
            final next = <Map<String, dynamic>>[
              if (st == 'planned') {'to': 'prepared', 'label': 'Prepared', 'permission': 'batch.operate', 'permitted': true, 'blocked_by': gaps, 'reopen': false},
              if (st == 'planned' || st == 'prepared') {'to': 'active', 'label': 'Running', 'permission': 'batch.operate', 'permitted': true, 'blocked_by': gaps, 'reopen': false},
              if (st == 'downstream') {'to': 'released', 'label': 'Released', 'permission': 'batch.release', 'permitted': true, 'blocked_by': releaseReady ? <String>[] : releaseBlockers, 'reopen': false},
            ];
            return jsonResponse({'batch_id': id, 'status': st, 'label': st, 'steps': stepper, 'step_index': stepper.indexWhere((e) => e['status'] == st), 'side_state': null, 'next': next});
          }
          if (rest == 'upstream/') {
            final ready = upstreamMissing.isEmpty;
            return jsonResponse({
              'batch_id': id, 'ready': ready, 'missing': upstreamMissing, 'editable': upstreamEditable,
              'checklist': [
                {'key': 'media', 'label': 'Media and lots', 'done': ready || !upstreamMissing.any((g) => g.contains('media'))},
                {'key': 'sterilisation', 'label': 'Sterilisation', 'done': ready},
                {'key': 'seed_train', 'label': 'Seed train', 'done': ready},
                {'key': 'calibration', 'label': 'Probe calibration', 'done': ready},
                {'key': 'strain', 'label': 'Strain reference', 'done': ready},
              ],
              'media': {'medium_name': 'YPD', 'components': [{'name': 'Glucose', 'quantity': 20, 'unit': 'g/L', 'lot_number': 'LOT-GLC-2026-14'}]},
              'sterilisation': ready ? {'temperature_c': 121, 'hold_minutes': 20, 'f0_value': 20.0, 'f0_source': 'calculated', 'recorded_by_name': 'Daniel Okafor'} : null,
              'seed_train': ready ? {'parent_batch_code': null, 'seed_id': 'SEED-SC-001', 'inoculum_volume_ml': 25000, 'od600': 4.5, 'age_hours': 14} : null,
              'strain': {'cell_bank_id': 'MCB-SC-2401', 'passage_number': 3},
              'calibrations': ready ? [{'probe': 'ph', 'buffer_low': 4.01, 'buffer_high': 7.0, 'calibrated_on': '2026-12-19'}, {'probe': 'do', 'buffer_low': 0, 'buffer_high': 100, 'calibrated_on': '2026-12-19'}] : [],
            });
          }
          if (rest.startsWith('upstream/') && req.method == 'PUT') {
            if (writeError != null) return jsonResponse({'detail': writeError}, 400);
            return jsonResponse(jsonDecode(req.body));
          }
          if (rest == 'downstream/') {
            final steps = dsSteps;
            final last = steps.lastWhere((s) => s['recorded'] == true, orElse: () => {});
            return jsonResponse({
              'batch_id': id, 'status': b['status'], 'editable': b['status'] == 'downstream',
              'fermentation': {'titre_g_l': 20.0, 'volume_l': 50, 'quantity_g': 1000.0},
              'steps': steps,
              'stages': [
                {'label': 'Fermentation', 'quantity_g': 1000.0, 'pct_of_start': 100.0},
                for (final s in steps) if (s['recorded'] == true) {'label': s['label'], 'quantity_g': s['output_g'], 'pct_of_start': (s['output_g'] as double) / 10},
              ],
              'complete': steps.every((s) => s['recorded'] == true),
              'overall_recovery_pct': steps.every((s) => s['recorded'] == true) ? ((steps.last['output_g'] as double) / 10) : null,
              'recovery_so_far_pct': last.isEmpty ? null : (last['output_g'] as double) / 10,
              'final_product_g': steps.last['recorded'] == true ? steps.last['output_g'] : null,
              'product_qc': productQc, 'release_blockers': releaseReady ? <String>[] : releaseBlockers, 'ready_to_release': releaseReady,
              'released': b['status'] == 'released', 'released_by': b['status'] == 'released' ? 'Q. Analyst' : '',
            });
          }
          final mds = RegExp(r'^downstream/(\w+)/$').firstMatch(rest);
          if (mds != null && req.method == 'PUT') {
            if (writeError != null) return jsonResponse({'detail': writeError}, 400);
            final body = jsonDecode(req.body) as Map<String, dynamic>;
            final step = dsSteps.firstWhere((s) => s['kind'] == mds.group(1));
            step.addAll({'recorded': true, 'input_g': (body['input_g'] as num).toDouble(), 'output_g': (body['output_g'] as num).toDouble(),
                'yield_pct': ((body['output_g'] as num) / (body['input_g'] as num) * 100).toDouble(), 'operator': 'Daniel Okafor', 'recorded_at': '2026-12-20T09:00:00Z'});
            return jsonResponse({'ok': true});
          }
          if (rest == 'product-qc/' && req.method == 'PUT') {
            if (writeError != null) return jsonResponse({'detail': writeError}, 400);
            final body = jsonDecode(req.body) as Map<String, dynamic>;
            productQc = {'purity_pct': body['purity_pct'], 'potency_value': body['potency_value'], 'potency_unit': body['potency_unit'] ?? 'IU/mg', 'entered_by': 'Q. Analyst'};
            return jsonResponse({'ok': true});
          }
          if (rest == 'trace/') {
            return jsonResponse({
              'batch_id': id, 'batch_code': b['batch_code'],
              'chain': [
                {'type': 'product', 'label': 'Final product', 'ref': {'kind': 'batch', 'batch_id': id, 'tab': 'downstream'}, 'final_product_g': null, 'qc': null, 'released': false},
                {'type': 'downstream', 'label': 'Downstream run', 'ref': {'kind': 'batch', 'batch_id': id, 'tab': 'downstream'}, 'steps': [{'label': 'Harvest', 'yield_pct': 95.0, 'operator': 'Daniel Okafor'}], 'overall_recovery_pct': null},
                {'type': 'batch', 'label': 'Fermentation batch', 'ref': {'kind': 'batch', 'batch_id': id, 'tab': 'overview'}, 'batch_code': b['batch_code'], 'name': b['name'], 'organism': b['organism'], 'status': b['status']},
                {'type': 'seed', 'label': 'Seed', 'ref': {'kind': 'batch', 'batch_id': 3, 'tab': 'overview'}, 'seed_id': '', 'parent_batch': {'batch_id': 3, 'batch_code': 'B-300'}, 'inoculum_volume_ml': 25000, 'od600': 4.5, 'age_hours': 14, 'genealogy': [{'batch_id': 3, 'batch_code': 'B-300'}]},
                {'type': 'media', 'label': 'Media lots', 'ref': {'kind': 'batch', 'batch_id': id, 'tab': 'upstream'}, 'medium': 'YPD', 'lots': [{'component': 'Glucose', 'lot_number': 'LOT-GLC-2026-14', 'quantity': 20, 'unit': 'g/L', 'ref': {'kind': 'lot', 'value': 'LOT-GLC-2026-14'}, 'also_used_in': ['B-300']}]},
                {'type': 'strain', 'label': 'Strain', 'ref': {'kind': 'cellbank', 'value': 'MCB-SC-2401'}, 'cell_bank_id': 'MCB-SC-2401', 'passage_number': 3, 'also_used_in': ['B-300']},
              ],
              'cascade': {'stages': [], 'overall_recovery_pct': null, 'complete': false},
            });
          }
          final mrj = RegExp(r'^samples/(\d+)/reject/$').firstMatch(rest);
          if (mrj != null && req.method == 'POST') {
            if (writeError != null) return jsonResponse({'detail': writeError}, 400);
            final smp = samples.firstWhere((e) => e['id'] == int.parse(mrj.group(1)!));
            final reason = (jsonDecode(req.body) as Map<String, dynamic>)['reason'];
            smp.addAll({'qc_verified': false, 'qc_rejected': true, 'qc_reject_reason': reason, 'qc_rejected_by': 'Q. Analyst'});
            return jsonResponse(smp);
          }
          if (rest == 'kpis/') {
            return jsonResponse(kpisBody ?? {
              'kpis': {'titre': 41.5, 'yp_s': 0.42, 'yx_s': 0.11, 'productivity': 1.2, 'pct_of_theoretical': 82.5,
                       'check_data': true, 'check_data_reasons': ['Biomass looks too low for this substrate.'], 'frozen': false},
              'spec': {'pct_in_spec_overall': 96.4},
            });
          }
          if (rest == 'readings/') {
            if (req.method == 'POST') return jsonResponse(jsonDecode(req.body), 201);
            return jsonResponse({'batch_id': id, 'count': noReadings ? 0 : readings.length, 'results': noReadings ? [] : readings});
          }
          if (rest == 'samples/') {
            if (req.method == 'POST') {
              final body = jsonDecode(req.body) as Map<String, dynamic>;
              samples.add({'id': 30 + samples.length, ...body, 'biomass_value': body['biomass_g_l'], 'qc_verified': false});
              return jsonResponse(samples.last, 201);
            }
            return jsonResponse({'count': samples.length, 'results': samples});
          }
          if (RegExp(r'^samples/22/signature/$').hasMatch(rest)) {
            return jsonResponse({'verified': true, 'signed_by': 'Q. Analyst', 'image': 'data:image/png;base64,${tinySignature ? tinyPng : signaturePng}'});
          }
          if (RegExp(r'^samples/\d+/signature/$').hasMatch(rest)) return jsonResponse({'verified': false, 'signed_by': '', 'image': null});
          final ms = RegExp(r'^samples/(\d+)/(verify/)?$').firstMatch(rest);
          if (ms != null) {
            final sid = int.parse(ms.group(1)!);
            final smp = samples.firstWhere((e) => e['id'] == sid);
            if (ms.group(2) != null) {
              smp['qc_verified'] = true;
              smp['qc_verified_by'] = 'Q. Analyst';
              return jsonResponse(smp);
            }
            if (req.method == 'DELETE') {
              samples.removeWhere((e) => e['id'] == sid);
              return http.Response('', 204);
            }
            smp.addAll(jsonDecode(req.body) as Map<String, dynamic>);
            return jsonResponse(smp);
          }
          if (rest == 'report.pdf') {
            if (reportFails) return jsonResponse({'detail': 'Report generation failed.'}, 500);
            return http.Response.bytes([37, 80, 68, 70, 45, 49], 200, headers: {'content-type': 'application/pdf'});
          }
          if (rest == 'readings/import-csv/') {
            if (!req.headers['content-type']!.startsWith('multipart/form-data')) return jsonResponse({'detail': 'bad'}, 400);
            return jsonResponse({'created_count': 3}, 201);
          }
        }
        if (path.endsWith('/alerts/unread-count/')) {
          return jsonResponse({'unread_count': noAlerts ? 0 : alerts.where((a) => a['is_read'] != true).length});
        }
        final mr = RegExp(r'/alerts/(\d+)/mark-read/').firstMatch(path);
        if (mr != null) {
          final a = alerts.firstWhere((e) => e['id'] == int.parse(mr.group(1)!));
          a['is_read'] = true;
          return jsonResponse(a);
        }
        if (path.endsWith('/api/alerts/')) {
          var list = noAlerts ? <Map<String, dynamic>>[] : alerts;
          if ((q['severity'] ?? '').isNotEmpty) list = list.where((a) => a['severity'] == q['severity']).toList();
          if (q['batch'] != null) list = list.where((a) => a['state'] == (q['state'] ?? a['state'])).toList();
          return jsonResponse({'count': list.length, 'results': list});
        }
        return jsonResponse({'detail': 'Not found.'}, 404);
      });

  ApiClient api([TokenStore? store]) =>
      ApiClient(baseUrl: 'http://test.local/', tokens: store ?? MemoryTokenStore(), client: client);
}
