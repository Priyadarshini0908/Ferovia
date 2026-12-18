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
  static const alertThresholds = 'alert.thresholds';
  static const simulator = 'simulator.run';
  static const ai = 'ai.recommend';
  static const report = 'report.generate';
  static const organisms = 'organism.manage';
  static const users = 'user.manage';

  /// Bottom-navigation entries (tags) visible with these permissions.
  static List<String> navTags(Set<String> p) => [
        'nav_dashboard_tab',
        'nav_batches_tab',
        if (p.contains(simulator)) 'nav_digital_twin_tab',
        if (p.contains(ai)) 'nav_afie_tab',
        'nav_alerts_tab',
        'nav_profile_tab',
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
  static bool canEditOrganisms(Set<String> p) => p.contains(organisms) || p.contains(alertThresholds);
  static bool hasSettings(Set<String> p) => canManageUsers(p) || canEditOrganisms(p);
  static bool canAcknowledge(Set<String> p) => p.contains(alertAck);
  static bool canDownloadReport(Set<String> p) => p.contains(report);
  static bool canSimulate(Set<String> p) => p.contains(simulator);
  static bool canUseAfieAndAi(Set<String> p) => p.contains(ai);

  static bool _is(String status, String s) => status.toLowerCase() == s;
  static bool canComplete(Set<String> p, String status) => p.contains(batchComplete) && !_is(status, 'completed');
  static bool canReopen(Set<String> p, String status) => p.contains(batchReopen) && _is(status, 'completed');
  static bool canAddReadings(Set<String> p, String status) => p.contains(readingAdd) && !_is(status, 'completed');
  static bool canStart(Set<String> p, String status) =>
      p.contains(batchOperate) && (_is(status, 'planned') || _is(status, 'paused'));
  static bool canPause(Set<String> p, String status) => p.contains(batchOperate) && _is(status, 'active');
  static bool canAbort(Set<String> p, String status) =>
      p.contains(batchOperate) && (_is(status, 'planned') || _is(status, 'active') || _is(status, 'paused'));

  static bool canEditBatch(Set<String> p) => p.contains(batchEdit);
  static bool canDeleteBatch(Set<String> p) => p.contains(batchDelete);
  /// Completed batches are locked for samples whatever the permissions.
  static bool canChangeSamples(Set<String> p, String status) => p.contains(sampleManage) && !_is(status, 'completed');
  static bool canDeleteSamples(Set<String> p, String status) => p.contains(sampleDelete) && !_is(status, 'completed');
  /// QC sign-off does not change data, so it is also allowed on a completed batch.
  static bool canVerifySamples(Set<String> p) => p.contains(qcVerify);

  /// Batch form inputs that are measurements: on an existing batch only who records them may change them.
  static Set<String> lockedFields(Set<String> p) => {
        if (!p.contains(readingAdd)) ...{'current_temp', 'current_ph', 'do'},
        if (!p.contains(sampleManage)) ...{'substrate', 'biomass'},
      };

  /// Form status choices: the current one plus the changes these permissions allow ('' = new batch).
  static List<String> formStatuses(List<String> all, Set<String> p, String current) => all.where((to) {
        if (to == current) return true;
        if (to == 'completed') return p.contains(batchComplete);
        if (current == 'completed') return p.contains(batchReopen);
        return (current.isEmpty && to == 'planned') || p.contains(batchOperate);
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
