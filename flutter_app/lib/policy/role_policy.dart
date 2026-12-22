/// What the app shows. Every control follows the signed-in user's permission codes (from the profile API), never the
/// account type or designation name. The server enforces the same codes. Port of the Kotlin RolePolicy.
class RolePolicy {
  static const batchView = 'batch.view';
  static const batchCreate = 'batch.create';
  static const batchEdit = 'batch.edit_setpoints';
  static const batchComplete = 'batch.complete';
  static const batchReopen = 'batch.reopen';
  static const batchDelete = 'batch.delete';
  static const sampleManage = 'sample.manage';
  static const alertAck = 'alert.acknowledge';
  static const batchOperate = 'batch.operate';
  static const readingAdd = 'reading.add';
  static const sampleDelete = 'sample.delete';
  static const qcVerify = 'qc.verify';
  static const sampleReject = 'sample.reject';
  static const upstreamRecord = 'upstream.record';
  static const downstreamRecord = 'downstream.record';
  static const productQc = 'product_qc.enter';
  static const batchRelease = 'batch.release';
  static const alertThresholds = 'alert.thresholds';
  static const simulator = 'simulator.run';
  static const ai = 'ai.recommend';
  static const report = 'report.generate';
  static const organisms = 'organism.manage';
  static const users = 'user.manage';

  /// Bottom-navigation entries (tags) visible with these permissions.
  static List<String> navTags(Set<String> p) => [
        'nav_dashboard_tab', // Home
        'nav_batches_tab',
        'nav_alerts_tab',
        'nav_profile_tab', // Settings
      ];

  static bool isViewOnly(Set<String> p) => p.every((c) => c == batchView || c == 'device.view');
  static bool canCreateBatch(Set<String> p) => p.contains(batchCreate);
  /// Every permission code with its plain-words label (same wording as the server; the server's list is Admin-only).
  static const permissionLabels = <String, String>{
    'batch.view': 'View the dashboard, batches, samples, KPIs and alerts',
    'batch.create': 'Create batches (also CSV import and photos)',
    'batch.edit_setpoints': 'Edit batch details and setpoints',
    'batch.operate': 'Start, pause and abort batches',
    'batch.complete': 'Mark a batch Completed',
    'batch.reopen': 'Reopen a Completed batch',
    'batch.delete': 'Delete batches',
    'reading.add': 'Add sensor readings (manual and CSV)',
    'sample.manage': 'Add and edit lab results (samples)',
    'sample.delete': 'Delete samples',
    'qc.verify': 'Mark lab results QC verified',
    'sample.reject': 'Reject a lab result with a reason',
    'upstream.record': 'Record upstream data (media lots, sterilisation, seed, calibration, strain)',
    'downstream.record': 'Record downstream steps and start downstream processing',
    'product_qc.enter': 'Enter final product QC (purity, potency)',
    'batch.release': 'Release a batch after QC sign-off',
    'alert.acknowledge': 'Acknowledge alerts',
    'simulator.run': 'Run the Kinetic Simulator',
    'ai.recommend': 'Run AFIE evaluations and AI recommendations',
    'report.generate': 'Download batch reports (PDF)',
    'device.view': 'View devices',
    'device.manage': 'Manage devices',
    'alert.thresholds': 'Edit alert thresholds',
    'organism.manage': 'Edit organism presets',
    'user.manage': 'Manage users and their designations',
  };

  static bool canManageUsers(Set<String> p) => p.contains(users);
  static bool canManageOrganisms(Set<String> p) => p.contains(organisms);
  static bool canEditAlertThresholds(Set<String> p) => p.contains(alertThresholds) || p.contains(organisms);
  static bool canEditOrganisms(Set<String> p) => p.contains(organisms) || p.contains(alertThresholds);
  static bool hasSettings(Set<String> p) => canManageUsers(p) || canEditOrganisms(p);
  static bool canAcknowledge(Set<String> p) => p.contains(alertAck);
  static bool canDownloadReport(Set<String> p) => p.contains(report);
  static bool canSimulate(Set<String> p) => p.contains(simulator);
  static bool canUseAfieAndAi(Set<String> p) => p.contains(ai);

  static bool _is(String status, String s) => status.toLowerCase() == s;
  /// Completed, Downstream and Released all keep the batch data locked.
  static bool isLocked(String status) => _is(status, 'completed') || _is(status, 'downstream') || _is(status, 'released');
  static bool canComplete(Set<String> p, String status) => p.contains(batchComplete) && (_is(status, 'active') || _is(status, 'paused'));
  static bool canReopen(Set<String> p, String status) => p.contains(batchReopen) && (_is(status, 'completed') || _is(status, 'downstream'));
  static bool canAddReadings(Set<String> p, String status) => p.contains(readingAdd) && !isLocked(status);
  /// Readings and lab samples exist only while the culture is in the fermenter. The server refuses them in every other state.
  static bool notStarted(String status) => _is(status, 'planned') || _is(status, 'prepared');
  static bool isAborted(String status) => _is(status, 'aborted');
  /// The line shown instead of (or above) a data form that cannot be used now; null when the batch is running.
  static String? runNote(String status, String what) => notStarted(status)
      ? 'This batch has not started yet: $what can only be recorded once it is Running.'
      : isAborted(status) ? 'The batch was aborted: $what can no longer be added.' : null;
  static bool canPrepare(Set<String> p, String status) => p.contains(batchOperate) && _is(status, 'planned');
  static bool canStart(Set<String> p, String status) =>
      p.contains(batchOperate) && (_is(status, 'planned') || _is(status, 'prepared') || _is(status, 'paused'));
  static bool canPause(Set<String> p, String status) => p.contains(batchOperate) && _is(status, 'active');
  static bool canAbort(Set<String> p, String status) =>
      p.contains(batchOperate) && (_is(status, 'planned') || _is(status, 'prepared') || _is(status, 'active') || _is(status, 'paused'));
  static bool canStartDownstream(Set<String> p, String status) => p.contains(downstreamRecord) && _is(status, 'completed');
  static bool canRelease(Set<String> p, String status) => p.contains(batchRelease) && _is(status, 'downstream');
  static bool canRecordUpstream(Set<String> p, String status) =>
      p.contains(upstreamRecord) && (_is(status, 'planned') || _is(status, 'prepared'));
  static bool canRecordDownstream(Set<String> p, String status) => p.contains(downstreamRecord) && _is(status, 'downstream');
  static bool canEnterProductQc(Set<String> p, String status) => p.contains(productQc) && _is(status, 'downstream');
  static bool canRejectSamples(Set<String> p, String status) => p.contains(sampleReject) && !_is(status, 'released');

  static bool canEditBatch(Set<String> p) => p.contains(batchEdit);
  static bool canDeleteBatch(Set<String> p) => p.contains(batchDelete);
  /// Completed batches are locked for samples whatever the permissions.
  static bool canChangeSamples(Set<String> p, String status) => p.contains(sampleManage) && !isLocked(status);
  static bool canDeleteSamples(Set<String> p, String status) => p.contains(sampleDelete) && !isLocked(status);
  /// QC sign-off does not change data, so it is also allowed on a completed batch.
  static bool canVerifySamples(Set<String> p) => p.contains(qcVerify);

  /// Batch form inputs that are measurements: on an existing batch only who records them may change them.
  /// A batch that has not started has nothing measured yet: nobody may type measurements in (the server refuses it too).
  static Set<String> lockedFields(Set<String> p, [String status = '']) => {
        if (!p.contains(readingAdd) || notStarted(status)) ...{'current_temp', 'current_ph', 'do'},
        if (!p.contains(sampleManage) || notStarted(status)) ...{'substrate', 'biomass'},
      };

  /// Form status choices. The server only lets a batch be CREATED as Planned (or as finished history), and every later step goes
  /// through the stepper on the batch page, so the form offers the current status and, for a new batch, Planned/Completed.
  static List<String> formStatuses(List<String> all, Set<String> p, String current) => all.where((to) {
        if (to == current) return true;
        if (current.isEmpty) return to == 'planned' || (to == 'completed' && p.contains(batchComplete));
        return false;
      }).toList();

  /// "Signed in as <name> · <title>"
  static String title(String designation, String role) =>
      designation.trim().isNotEmpty ? designation : (role == 'admin' ? 'Admin' : 'No designation yet');
}

/// The same strength rule the server enforces.
class PasswordRules {
  static const hint = 'At least 8 characters: upper and lower case letters, a number and a symbol.';

  static String? problem(String password, String confirm) {
    if (password != confirm) return 'Passwords do not match.';
    final hasLower = password.contains(RegExp(r'[a-z]'));
    final hasUpper = password.contains(RegExp(r'[A-Z]'));
    final hasDigit = password.contains(RegExp(r'[0-9]'));
    final hasSymbol = password.contains(RegExp(r'[^a-zA-Z0-9]'));
    if (password.length < 8 || !hasLower || !hasUpper || !hasDigit || !hasSymbol) return hint;
    return null;
  }
}
