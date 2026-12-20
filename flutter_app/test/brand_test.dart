import 'dart:io';

import 'package:ferovia_flutter/app.dart';
import 'package:ferovia_flutter/theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_svg/flutter_svg.dart';
import 'package:flutter_test/flutter_test.dart';

import 'phase3_test.dart' show boot, byTag, close, openFirstBatch, scrollTo;
import 'test_helpers.dart';

const engineerPerms = ['batch.view', 'batch.create', 'simulator.run', 'ai.recommend', 'sample.add', 'alert.acknowledge', 'report.generate'];
const adminPerms = ['batch.view', 'user.manage', 'role.manage', 'report.generate'];

void main() {
  group('brand: logo, tagline, name', () {
    testWidgets('the login screen shows the Ferovia icon, the name and the tagline, and never FermentIQ', (t) async {
      await t.pumpWidget(FeroviaApp(api: FakeBackend().api(null)));
      await t.pumpAndSettle();
      expect(find.text('MONITOR. PREDICT. VERIFY.'), findsOneWidget);
      expect(find.text('FEROVIA'), findsOneWidget);
      expect(find.textContaining('FermentIQ'), findsNothing);
      final svgs = t.widgetList<SvgPicture>(find.byType(SvgPicture)).toList();
      expect(svgs.length, 1);
      await close(t);
    });

    testWidgets('after sign in the tagline is not repeated anywhere; the top bar carries the Ferovia lockup', (t) async {
      await boot(t, FakeBackend(), perms: engineerPerms);
      expect(find.text('MONITOR. PREDICT. VERIFY.'), findsNothing);
      expect(byTag('app_wordmark'), findsWidgets);
      expect(find.text('FEROVIA'), findsWidgets);
      expect(find.textContaining('FermentIQ'), findsNothing);
      await close(t);
    });
  });

  group('brand: palette', () {
    test('the seven brand colours are exactly the ones in the brand README', () {
      expect(brandNavy, const Color(0xFF0A2540));
      expect(brandNavy2, const Color(0xFF0E2F4F));
      expect(brandTeal, const Color(0xFF2A9D8F));
      expect(brandTealLight, const Color(0xFF45B3A4));
      expect(brandSlate, const Color(0xFF64748B));
      expect(brandMist, const Color(0xFFF1F5F9));
      expect(brandLine, const Color(0xFFE2E8F0));
    });

    test('dark theme: navy ground, navy 2 cards, teal primary; light theme: mist ground, white cards, line borders', () {
      final d = feroviaTheme(dark: true), l = feroviaTheme(dark: false);
      expect(d.scaffoldBackgroundColor, brandNavy);
      expect(d.colorScheme.surface, brandNavy2);
      expect(d.colorScheme.primary, brandTeal);
      expect(l.scaffoldBackgroundColor, brandMist);
      expect(l.colorScheme.primary, brandTeal);
      expect(l.colorScheme.outline, brandLine);
      expect(l.colorScheme.onSurface, brandNavy);
    });

    test('every brand file the app uses is declared and present', () {
      for (final f in ['ferovia_icon_dark', 'ferovia_icon_light', 'ill_bioreactor', 'ill_checklist', 'ill_growth', 'ill_alert', 'ill_samples', 'ill_downstream']) {
        expect(File('assets/brand/$f.svg').existsSync(), true, reason: f);
      }
      expect(File('assets/images/logo.svg').existsSync(), false, reason: 'the old logo is gone');
    });
  });

  group('brand: illustrations in empty states and section headers', () {
    testWidgets('Batches empty state, Alerts all clear and Samples empty each show their picture', (t) async {
      final be = FakeBackend()..noAlerts = true;
      await boot(t, be, perms: engineerPerms);
      await t.tap(byTag('nav_alerts_tab'));
      await t.pumpAndSettle();
      expect(byTag('alerts_empty'), findsOneWidget);
      expect(find.descendant(of: byTag('alerts_empty'), matching: find.byType(SvgPicture)), findsOneWidget);
      await t.tap(byTag('nav_batches_tab'));
      await t.pumpAndSettle();
      await t.enterText(byTag('batches_search_input'), 'zzzz');
      await t.pumpAndSettle(const Duration(seconds: 1));
      expect(find.descendant(of: byTag('batches_empty'), matching: find.byType(SvgPicture)), findsOneWidget);
      await close(t);

      final be2 = FakeBackend()..samples = [];
      await boot(t, be2, perms: engineerPerms);
      await openFirstBatch(t, tab: 'process');
      await scrollTo(t, 'batch_detail_samples_empty');
      expect(find.descendant(of: byTag('batch_detail_samples_empty'), matching: find.byType(SvgPicture)), findsOneWidget);
      await close(t);
    });

    testWidgets('Upstream, Analysis and Downstream open with their picture and a one-line caption', (t) async {
      await boot(t, FakeBackend(), perms: engineerPerms);
      for (final (tab, tag, caption) in [
        ('process', 'upstream_illustration', 'Record what went into the batch before it starts.'),
        ('analysis', 'analysis_illustration', 'Simulate, evaluate and predict this batch.'),
        ('downstream', 'downstream_illustration', 'From harvest to a released product.'),
      ]) {
        await openFirstBatch(t, tab: tab);
        expect(byTag(tag), findsOneWidget, reason: tab);
        expect(find.text(caption), findsOneWidget, reason: tab);
        final size = t.getSize(find.descendant(of: byTag(tag), matching: find.byType(SizedBox)).first);
        expect(size.width >= 140 && size.width <= 180, true, reason: '$tab picture is ${size.width}px');
        await t.pageBack();
        await t.pumpAndSettle();
      }
      await close(t);
    });
  });

  group('settings: My account first, then users, roles, about', () {
    testWidgets('an Admin sees My account, Users and employees, Roles and permissions, About in that order', (t) async {
      await boot(t, FakeBackend(), perms: adminPerms);
      await t.tap(byTag('nav_profile_tab'));
      await t.pumpAndSettle();
      expect(find.text('Settings'), findsWidgets);
      expect(find.descendant(of: byTag('profile_title_text'), matching: find.text('My account')), findsOneWidget);
      // scrolling down meets the sections in this order (the scroll position only grows)
      var last = -1.0;
      for (final tag in ['profile_title_text', 'settings_users_title', 'settings_roles_title', 'settings_about_title']) {
        await scrollTo(t, tag);
        expect(byTag(tag), findsOneWidget, reason: tag);
        final pos = t.state<ScrollableState>(find.byType(Scrollable).hitTestable().first).position.pixels;
        expect(pos >= last, true, reason: '$tag came before the previous section');
        last = pos;
      }
      await close(t);
    });

    testWidgets('someone who may not manage users does not get the users and roles sections', (t) async {
      await boot(t, FakeBackend(), perms: engineerPerms);
      await t.tap(byTag('nav_profile_tab'));
      await t.pumpAndSettle();
      expect(byTag('profile_title_text'), findsOneWidget);
      await scrollTo(t, 'settings_about_title');
      expect(byTag('settings_users_title'), findsNothing);
      expect(byTag('settings_roles_title'), findsNothing);
      await close(t);
    });
  });
}
