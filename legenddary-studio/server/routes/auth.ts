import { randomBytes, randomUUID } from 'node:crypto';
import { Router } from 'express';
import { z } from 'zod';
import { getFeatures } from '../config.js';
import * as repo from '../repo.js';
import { endSession, hashPassword, startSession, verifyPassword } from '../services/auth.js';

const router = Router();

const DEMO_NAME = 'Demo Explorer';

const registerSchema = z.object({
  name: z.string().trim().min(1, 'Add your name.').max(50, 'Keep your name under 50 characters.'),
  email: z.string().trim().toLowerCase().email('Enter a valid email address.').max(120, 'That email is too long.'),
  password: z.string().min(8, 'Use at least 8 characters for your password.').max(100, 'That password is too long.'),
});

const loginSchema = z.object({
  email: z.string().trim().toLowerCase().min(1, 'Enter your email address.').max(120),
  password: z.string().min(1, 'Enter your password.').max(100),
});

function firstIssue(error: z.ZodError): string {
  return error.issues[0]?.message || 'Please check the form and try again.';
}

router.post('/register', (req, res) => {
  const parsed = registerSchema.safeParse(req.body ?? {});
  if (!parsed.success) {
    res.status(400).json({ error: firstIssue(parsed.error) });
    return;
  }
  const { name, email, password } = parsed.data;
  if (repo.findUserByEmail(email)) {
    res.status(409).json({ error: 'An account with this email already exists. Try signing in instead.' });
    return;
  }
  const row = repo.insertUser({
    id: repo.newId('user'),
    name: name.replace(/\s+/g, ' '),
    email,
    passwordHash: hashPassword(password),
  });
  repo.seedStarterCharacters(row.id);
  startSession(res, row.id);
  res.status(201).json({ user: repo.toPublicUser(row), features: getFeatures() });
});

router.post('/login', (req, res) => {
  const parsed = loginSchema.safeParse(req.body ?? {});
  if (!parsed.success) {
    res.status(400).json({ error: firstIssue(parsed.error) });
    return;
  }
  const row = repo.findUserByEmail(parsed.data.email);
  if (!row || !verifyPassword(parsed.data.password, row.password_hash)) {
    res.status(401).json({ error: 'Email or password is not correct. Try again.' });
    return;
  }
  startSession(res, row.id);
  res.json({ user: repo.toPublicUser(row), features: getFeatures() });
});

/** Gives each visitor a private demo account with its own starter characters. */
router.post('/demo', (req, res) => {
  // Remove expired demos first, so an expired demo session gets a fresh account.
  repo.cleanupDemoAccounts();
  if (req.user) {
    const existing = repo.findUserById(req.user.id);
    if (existing?.is_demo) {
      res.json({ user: repo.toPublicUser(existing), features: getFeatures(), demo: true });
      return;
    }
    if (existing) {
      // A real account stays signed in. The demo never replaces it.
      res.json({ user: repo.toPublicUser(existing), features: getFeatures(), demo: false });
      return;
    }
    // The session belonged to an expired demo account that cleanup just removed.
  }
  const row = repo.insertUser({
    id: repo.newId('user'),
    name: DEMO_NAME,
    email: `demo+${randomUUID()}@legenddary.studio`,
    passwordHash: hashPassword(randomBytes(24).toString('hex')),
    isDemo: true,
  });
  repo.seedStarterCharacters(row.id);
  startSession(res, row.id);
  res.json({ user: repo.toPublicUser(row), features: getFeatures(), demo: true });
});

router.post('/logout', (req, res) => {
  endSession(req, res);
  res.json({ ok: true });
});

router.get('/me', (req, res) => {
  res.json({ user: req.user ?? null, features: getFeatures() });
});

export default router;
