import 'package:flutter/material.dart';
import 'package:flutter_svg/flutter_svg.dart';
import 'package:provider/provider.dart';

import '../state/sync_controller.dart';
import '../state/theme_controller.dart';
import '../theme.dart';

/// Gives a widget the same test id the Kotlin app uses (`testTag`): a Flutter [Key] for widget tests and a
/// [Semantics.identifier] (shown as resource-id on Android) for Appium. [label] is read by screen readers.
Widget tagged(String tag, Widget child, {String? label, bool container = false}) {
  return Semantics(
    identifier: tag,
    label: label,
    container: container,
    child: KeyedSubtree(key: Key(tag), child: child),
  );
}

/// The Ferovia app icon (ferovia_brand/logo/ferovia_icon_dark.svg), the one logo used everywhere.
class FeroviaLogo extends StatelessWidget {
  final double height;
  const FeroviaLogo({super.key, this.height = 110});
  @override
  Widget build(BuildContext context) =>
      ExcludeSemantics(child: SvgPicture.asset('assets/brand/ferovia_icon_dark.svg', height: height, width: height));
}

/// Horizontal lockup: the icon and FEROVIA. On a light background the light icon and navy letters, on navy the dark
/// icon and white letters (the brand kit's lockup_light / lockup_dark; the lettering is drawn as text so it uses the app font).
class Wordmark extends StatelessWidget {
  final double height;
  final String tag;
  const Wordmark({super.key, this.height = 30, this.tag = 'app_wordmark'});
  @override
  Widget build(BuildContext context) {
    final dark = context.fx.dark;
    return tagged(
      tag,
      Row(mainAxisSize: MainAxisSize.min, children: [
        ExcludeSemantics(child: SvgPicture.asset(dark ? 'assets/brand/ferovia_icon_dark.svg' : 'assets/brand/ferovia_icon_light.svg', height: height, width: height)),
        SizedBox(width: height * 0.3),
        Semantics(
          label: 'Ferovia',
          child: ExcludeSemantics(
            child: Text('FEROVIA',
                style: TextStyle(fontSize: height * 0.7, fontWeight: FontWeight.w700, letterSpacing: height * 0.7 * 0.12, color: dark ? Colors.white : brandNavy)),
          ),
        ),
      ]),
      label: 'Ferovia',
    );
  }
}

/// MONITOR. PREDICT. VERIFY. Shown under the logo on the splash and login screens only.
class Tagline extends StatelessWidget {
  final String tag;
  const Tagline({super.key, this.tag = 'tagline_text'});
  @override
  Widget build(BuildContext context) => tagged(
        tag,
        Text('MONITOR. PREDICT. VERIFY.',
            textAlign: TextAlign.center, style: TextStyle(fontSize: 12, fontWeight: FontWeight.w500, letterSpacing: 12 * 0.17, color: context.fx.dark ? brandLine : brandSlate)),
        label: 'Monitor. Predict. Verify.',
      );
}

/// One of the brand illustrations (140 to 180 px, centred) with a one-line caption. Empty states and section headers only.
class Illustration extends StatelessWidget {
  final String name; // 'bioreactor', 'checklist', 'growth', 'alert', 'samples', 'downstream'
  final String caption;
  final String tag;
  final double size;
  final bool showCaption;
  const Illustration({super.key, required this.name, required this.caption, required this.tag, this.size = 150, this.showCaption = true});
  @override
  Widget build(BuildContext context) {
    assert(size >= 140 && size <= 180);
    return tagged(
      tag,
      Padding(
        padding: const EdgeInsets.symmetric(vertical: 8),
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          ExcludeSemantics(child: SizedBox(width: size, height: size, child: SvgPicture.asset('assets/brand/ill_$name.svg', fit: BoxFit.contain))),
          if (showCaption) ...[
            const SizedBox(height: 6),
            Text(caption, textAlign: TextAlign.center, style: TextStyle(fontSize: 13, color: context.fx.textMuted)),
          ],
        ]),
      ),
      label: caption,
      container: true,
    );
  }
}

/// "Synced just now" chip: green when online, amber when offline.
class SyncIndicator extends StatelessWidget {
  const SyncIndicator({super.key});
  @override
  Widget build(BuildContext context) {
    final sync = context.watch<SyncController>();
    final online = sync.online;
    final color = online ? statusSuccess : statusWarning;
    final text = !online
        ? 'Offline'
        : sync.syncedAt == null
            ? 'Connecting…'
            : 'Synced just now';
    return tagged(
      'sync_indicator',
      Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
        decoration: BoxDecoration(
          color: color.withValues(alpha: 0.15),
          borderRadius: BorderRadius.circular(50),
          border: Border.all(color: color),
        ),
        child: Row(mainAxisSize: MainAxisSize.min, children: [
          Container(width: 7, height: 7, decoration: BoxDecoration(color: color, shape: BoxShape.circle)),
          const SizedBox(width: 6),
          Text(text, style: TextStyle(color: color, fontSize: 11, fontWeight: FontWeight.w600)),
        ]),
      ),
      label: text,
    );
  }
}

/// Dark / light switch button.
class ThemeToggle extends StatelessWidget {
  const ThemeToggle({super.key});
  @override
  Widget build(BuildContext context) {
    final theme = context.watch<ThemeController>();
    return tagged(
      'theme_toggle_btn',
      IconButton(
        tooltip: theme.dark ? 'Switch to light theme' : 'Switch to dark theme',
        icon: Icon(theme.dark ? Icons.light_mode_outlined : Icons.dark_mode_outlined, color: context.fx.textSecondary),
        onPressed: theme.toggle,
      ),
    );
  }
}

class AppTopBar extends StatelessWidget {
  const AppTopBar({super.key});
  @override
  Widget build(BuildContext context) => const Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          // the logo shrinks a little on very narrow screens instead of overflowing the bar
          Flexible(child: FittedBox(fit: BoxFit.scaleDown, alignment: Alignment.centerLeft, child: Wordmark())),
          Row(mainAxisSize: MainAxisSize.min, children: [SyncIndicator(), ThemeToggle()]),
        ],
      );
}

/// Rounded card with a soft shadow; the base of every panel.
class AppCard extends StatelessWidget {
  final Widget child;
  final EdgeInsetsGeometry padding;
  final Color? accent;
  final VoidCallback? onTap;
  final String? tag;
  final String? label;
  const AppCard({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.all(16),
    this.accent,
    this.onTap,
    this.tag,
    this.label,
  });

  @override
  Widget build(BuildContext context) {
    Widget body = Container(
      decoration: context.fx.card(accent: accent),
      child: Material(
        color: Colors.transparent,
        borderRadius: BorderRadius.circular(20),
        child: InkWell(
          borderRadius: BorderRadius.circular(20),
          onTap: onTap,
          child: Padding(padding: padding, child: child),
        ),
      ),
    );
    if (tag != null) body = tagged(tag!, body, label: label, container: true);
    return body;
  }
}

class KpiCard extends StatelessWidget {
  final String label;
  final String value;
  final String tag;
  final Color accent;
  final IconData? icon;
  const KpiCard(
      {super.key, required this.label, required this.value, required this.tag, this.accent = tealPrimary, this.icon});

  @override
  Widget build(BuildContext context) {
    final fx = context.fx;
    return tagged(
      tag,
      Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(20),
          gradient: LinearGradient(
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
            colors: [accent.withValues(alpha: fx.dark ? 0.45 : 0.22), fx.surface],
          ),
          border: Border.all(color: accent.withValues(alpha: 0.5)),
          boxShadow: [BoxShadow(color: fx.shadow, blurRadius: 16, offset: const Offset(0, 6))],
        ),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
            Flexible(child: Text(label, style: TextStyle(fontSize: 12, color: fx.textSecondary))),
            if (icon != null) Icon(icon, color: accent, size: 20),
          ]),
          const SizedBox(height: 4),
          Text(value, style: TextStyle(fontSize: 24, fontWeight: FontWeight.w700, color: fx.text)),
        ]),
      ),
      label: '$label $value',
      container: true,
    );
  }
}

class StatusChip extends StatelessWidget {
  final String status;
  final String tag;
  const StatusChip(this.status, {super.key, required this.tag});
  @override
  Widget build(BuildContext context) => PillChip(status.toUpperCase(), color: statusColor(status), tag: tag, semantic: status);
}

/// A small coloured pill (status, severity, role).
class PillChip extends StatelessWidget {
  final String text;
  final Color color;
  final String? tag;
  final String? semantic;
  final IconData? icon;
  const PillChip(this.text, {super.key, required this.color, this.tag, this.semantic, this.icon});
  @override
  Widget build(BuildContext context) {
    final w = Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 3),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.16),
        borderRadius: BorderRadius.circular(50),
        border: Border.all(color: color),
      ),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        if (icon != null) ...[Icon(icon, size: 12, color: color), const SizedBox(width: 4)],
        Text(text, style: TextStyle(color: color, fontSize: 11, fontWeight: FontWeight.w700)),
      ]),
    );
    return tag == null ? w : tagged(tag!, w, label: semantic ?? text);
  }
}

class RoleBadge extends StatelessWidget {
  final String title;
  final String tag;
  const RoleBadge(this.title, {super.key, required this.tag});
  @override
  Widget build(BuildContext context) {
    final c = title.toLowerCase() == 'admin'
        ? statusSuccess
        : title.toLowerCase() == 'no designation yet'
            ? statusInfo
            : skySecondary;
    return PillChip(title, color: c, tag: tag);
  }
}

class SectionTitle extends StatelessWidget {
  final String text;
  final String tag;
  final Widget? trailing;
  const SectionTitle(this.text, this.tag, {super.key, this.trailing});
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(top: 14, bottom: 8),
        child: Row(children: [
          Container(
            width: 4,
            height: 18,
            decoration: BoxDecoration(color: context.fx.accent, borderRadius: BorderRadius.circular(2)),
          ),
          const SizedBox(width: 8),
          Expanded(
            child: tagged(tag, Text(text, style: Theme.of(context).textTheme.titleMedium), label: text),
          ),
          if (trailing != null) trailing!,
        ]),
      );
}

class LegendText extends StatelessWidget {
  final String text;
  final String tag;
  const LegendText(this.text, {super.key, required this.tag});
  @override
  Widget build(BuildContext context) =>
      tagged(tag, Text(text, style: TextStyle(fontSize: 12, color: context.fx.textMuted)), label: text);
}

class ErrorBanner extends StatelessWidget {
  final String message;
  final String tag;
  const ErrorBanner(this.message, {super.key, required this.tag});
  @override
  Widget build(BuildContext context) => tagged(
        tag,
        Container(
          width: double.infinity,
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(
            color: statusCritical.withValues(alpha: 0.12),
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: statusCritical),
          ),
          child: Row(children: [
            const Icon(Icons.error_outline, color: statusCritical, size: 18),
            const SizedBox(width: 8),
            Expanded(child: Text(message, style: const TextStyle(color: statusCritical, fontSize: 13))),
          ]),
        ),
        label: message,
        container: true,
      );
}

/// A friendly line (and icon) when a list has nothing in it.
class EmptyState extends StatelessWidget {
  final IconData icon;
  final String message;
  final String? hint;
  final String tag;
  /// A brand illustration (see [Illustration]) shown instead of the round icon; [message] is its one-line caption.
  final String? illustration;
  const EmptyState({super.key, required this.icon, required this.message, required this.tag, this.hint, this.illustration});
  @override
  Widget build(BuildContext context) {
    final fx = context.fx;
    return tagged(
      tag,
      Padding(
        padding: const EdgeInsets.symmetric(vertical: 28, horizontal: 24),
        child: Column(children: [
          if (illustration != null)
            ExcludeSemantics(child: SizedBox(width: 150, height: 150, child: SvgPicture.asset('assets/brand/ill_$illustration.svg', fit: BoxFit.contain)))
          else
            Container(
              width: 72,
              height: 72,
              decoration: BoxDecoration(color: fx.accent.withValues(alpha: 0.12), shape: BoxShape.circle),
              child: Icon(icon, size: 34, color: fx.accent),
            ),
          const SizedBox(height: 14),
          Text(message, textAlign: TextAlign.center, style: Theme.of(context).textTheme.titleMedium),
          if (hint != null && illustration == null) ...[   // a picture comes with a one-line caption, nothing more
            const SizedBox(height: 6),
            Text(hint!, textAlign: TextAlign.center, style: TextStyle(color: fx.textMuted, fontSize: 13)),
          ],
        ]),
      ),
      label: message,
      container: true,
    );
  }
}

/// Shimmering placeholder block shown while data loads.
class Skeleton extends StatefulWidget {
  final double height;
  final double? width;
  final double radius;
  const Skeleton({super.key, this.height = 16, this.width, this.radius = 12});
  @override
  State<Skeleton> createState() => _SkeletonState();
}

class _SkeletonState extends State<Skeleton> with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(vsync: this, duration: const Duration(milliseconds: 1200))..repeat();

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final fx = context.fx;
    return AnimatedBuilder(
      animation: _c,
      builder: (_, __) => Container(
        height: widget.height,
        width: widget.width,
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(widget.radius),
          gradient: LinearGradient(
            begin: Alignment(-1 + 2 * _c.value - 0.6, 0),
            end: Alignment(-1 + 2 * _c.value + 0.6, 0),
            colors: [fx.surfaceAlt, fx.border.withValues(alpha: 0.55), fx.surfaceAlt],
          ),
        ),
      ),
    );
  }
}

/// A list of card-shaped skeletons.
class SkeletonList extends StatelessWidget {
  final int count;
  final double itemHeight;
  final String tag;
  const SkeletonList({super.key, this.count = 4, this.itemHeight = 84, this.tag = 'skeleton_list'});
  @override
  Widget build(BuildContext context) => tagged(
        tag,
        Column(children: [
          for (var i = 0; i < count; i++) Padding(padding: const EdgeInsets.only(bottom: 12), child: Skeleton(height: itemHeight, radius: 20)),
        ]),
        label: 'Loading',
        container: true,
      );
}

class FeroviaTextField extends StatefulWidget {
  final TextEditingController controller;
  final String label;
  final String tag;
  final bool isPassword;
  final TextInputType keyboardType;
  final ValueChanged<String>? onChanged;
  final TextInputAction? textInputAction;
  final ValueChanged<String>? onSubmitted;
  final IconData? prefixIcon;
  final int maxLines;
  final String? errorText;
  final bool enabled;
  const FeroviaTextField({
    super.key,
    required this.controller,
    required this.label,
    required this.tag,
    this.isPassword = false,
    this.keyboardType = TextInputType.text,
    this.onChanged,
    this.textInputAction,
    this.onSubmitted,
    this.prefixIcon,
    this.maxLines = 1,
    this.errorText,
    this.enabled = true,
  });

  @override
  State<FeroviaTextField> createState() => _FeroviaTextFieldState();
}

class _FeroviaTextFieldState extends State<FeroviaTextField> {
  bool _hidden = true;
  @override
  Widget build(BuildContext context) {
    final fx = context.fx;
    return Semantics(
      identifier: widget.tag,
      child: TextField(
        key: Key(widget.tag),
        controller: widget.controller,
        enabled: widget.enabled,
        obscureText: widget.isPassword && _hidden,
        keyboardType: widget.keyboardType,
        autocorrect: false,
        enableSuggestions: !widget.isPassword,
        textInputAction: widget.textInputAction,
        onSubmitted: widget.onSubmitted,
        onChanged: widget.onChanged,
        maxLines: widget.isPassword ? 1 : widget.maxLines,
        style: TextStyle(color: fx.text),
        decoration: InputDecoration(
          labelText: widget.label,
          errorText: widget.errorText,
          prefixIcon: widget.prefixIcon == null ? null : Icon(widget.prefixIcon, color: fx.textMuted),
          suffixIcon: widget.isPassword
              ? tagged(
                  '${widget.tag}_toggle',
                  IconButton(
                    tooltip: _hidden ? 'Show password' : 'Hide password',
                    icon: Icon(_hidden ? Icons.visibility : Icons.visibility_off, color: fx.textMuted),
                    onPressed: () => setState(() => _hidden = !_hidden),
                  ),
                )
              : null,
        ),
      ),
    );
  }
}

class PrimaryButton extends StatelessWidget {
  final String text;
  final String tag;
  final bool loading;
  final VoidCallback? onPressed;
  final IconData? icon;
  const PrimaryButton({super.key, required this.text, required this.tag, this.loading = false, this.onPressed, this.icon});
  @override
  Widget build(BuildContext context) => tagged(
        tag,
        FilledButton(
          onPressed: loading ? null : onPressed,
          child: loading
              ? SizedBox(
                  width: 22,
                  height: 22,
                  child: CircularProgressIndicator(strokeWidth: 2.5, color: Theme.of(context).colorScheme.onPrimary))
              : Row(mainAxisAlignment: MainAxisAlignment.center, mainAxisSize: MainAxisSize.min, children: [
                  if (icon != null) ...[Icon(icon, size: 18), const SizedBox(width: 8)],
                  Text(text),
                ]),
        ),
        label: text,
        container: true,
      );
}

class SecondaryButton extends StatelessWidget {
  final String text;
  final String tag;
  final VoidCallback? onPressed;
  final IconData? icon;
  final Color? color;
  const SecondaryButton({super.key, required this.text, required this.tag, this.onPressed, this.icon, this.color});
  @override
  Widget build(BuildContext context) => tagged(
        tag,
        OutlinedButton(
          onPressed: onPressed,
          style: color == null
              ? null
              : OutlinedButton.styleFrom(foregroundColor: color, side: BorderSide(color: color!.withValues(alpha: 0.7))),
          child: Row(mainAxisAlignment: MainAxisAlignment.center, mainAxisSize: MainAxisSize.min, children: [
            if (icon != null) ...[Icon(icon, size: 18), const SizedBox(width: 8)],
            Flexible(child: Text(text, textAlign: TextAlign.center)),
          ]),
        ),
        label: text,
        container: true,
      );
}

/// Skeleton while loading the first time, an error with Retry if it failed.
class LoadState extends StatelessWidget {
  final bool loading;
  final String? error;
  final String prefix;
  final VoidCallback onRetry;
  const LoadState({super.key, required this.loading, required this.error, required this.prefix, required this.onRetry});
  @override
  Widget build(BuildContext context) {
    if (error != null) {
      return Column(children: [
        ErrorBanner(error!, tag: '${prefix}_error_banner'),
        const SizedBox(height: 8),
        SecondaryButton(text: 'Retry', tag: '${prefix}_retry_btn', icon: Icons.refresh, onPressed: onRetry),
      ]);
    }
    if (loading) return SkeletonList(tag: '${prefix}_loading');
    return const SizedBox.shrink();
  }
}

void showMessage(BuildContext context, String text, {bool error = false}) {
  final m = ScaffoldMessenger.of(context);
  m.hideCurrentSnackBar();
  m.showSnackBar(SnackBar(
    content: Row(children: [
      Icon(error ? Icons.error_outline : Icons.check_circle_outline, color: error ? statusCritical : statusSuccess, size: 18),
      const SizedBox(width: 8),
      Expanded(child: Text(text)),
    ]),
  ));
}
