import assert from 'node:assert/strict';
import test from 'node:test';
import { councilIssue, emailIssue, nameIssue, passwordIssue, registrationIssue } from '../frontend/src/account-validation.mjs';

test('email field follows the server email syntax without probing who owns it', () => {
  for (const email of ['asha+college@example.com', '\u00a0asha.patel@example.co.in\u00a0',
    'student@xn--bcher-kva.example', "o'neal@example.com", `${'a'.repeat(64)}@example.com`])
    assert.equal(emailIssue(email), '', email);
  for (const email of ['', 'asha@example', 'asha@@example.com', 'asha@example..com',
    'asha@-example.com', 'asha..patel@example.com', 'asha@example_com.com', 'asha@éxample.com', 'asha\n@example.com',
    `${'a'.repeat(65)}@example.com`, `asha@${'a'.repeat(64)}.com`])
    assert.ok(emailIssue(email), email);
});

test('registration and password reset enforce current strength; sign-in accepts existing passwords', () => {
  assert.equal(passwordIssue(''), 'Enter your password.');
  assert.equal(passwordIssue('short'), '');
  assert.equal(passwordIssue('Password123'), '');
  assert.equal(passwordIssue('short', true), 'Use at least 10 characters.');
  assert.equal(passwordIssue('PASSWORD123', true), 'Choose a less common password.');
  assert.match(passwordIssue('aaaaaabbbbb', true), /5 different/);
  assert.match(passwordIssue('🔑'.repeat(129), true), /128/);
  assert.equal(passwordIssue('long enough phrase', true), '');
  assert.equal(passwordIssue('😀😁😂🤣😃😄😅😆😉😊', true), '');
  assert.equal(passwordIssue(' abcdefghij ', true), '');
});

test('doctor inputs validate format rather than claiming credential verification', () => {
  assert.equal(nameIssue('आशा'), '');
  assert.match(nameIssue(' '), /full name/i);
  assert.match(nameIssue('x'.repeat(201)), /200/);
  assert.equal(councilIssue('Gujarat Medical Council'), '');
  assert.equal(councilIssue('ગુજરાત મેડિકલ કાઉન્સિલ'), '');
  assert.match(councilIssue('123'), /issuing council/i);
  assert.match(councilIssue('Medical Council / India'), /issuing council/i);
  for (const value of ['123', '123456789', 'ABC/12345', 'XY (2020)-678', 'A'.repeat(74)+'1'])
    assert.equal(registrationIssue(value), '');
  for (const value of ['', 'LETTERS', '-ABC/123', 'ABC?123', 'A'.repeat(75)+'1'])
    assert.ok(registrationIssue(value), value);
});
