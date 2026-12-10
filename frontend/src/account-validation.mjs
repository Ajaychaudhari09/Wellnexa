// Mirror the server's format and current new-password rules. These checks never
// contact the API or say whether an email, medical registration, or account exists.
const EMAIL_ATOM = /^[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+$/;
const DNS_LABEL = /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$/;
const COMMON = new Set(['password123', 'password1234', '1234567890', 'qwerty12345', 'letmein123',
  'welcome123', 'admin12345', '12345678910', 'iloveyou123', 'password2026']);
const length = value => [...value].length;

export function emailIssue(raw) {
  const value = raw.trim();
  if (!value) return 'Enter your email address.';
  const [local, domain, extra] = value.split('@');
  if (extra !== undefined || !local || !domain || local.length > 64 || value.length > 254 ||
      /[^\x21-\x7e]/.test(value) ||
      !local.split('.').every(atom => EMAIL_ATOM.test(atom)) ||
      domain.split('.').length < 2 || !domain.split('.').every(label => DNS_LABEL.test(label)))
    return 'Enter an email address such as name@example.com.';
  return '';
}

export function passwordIssue(value, isNew = false) {
  if (!value) return isNew ? 'Choose a password.' : 'Enter your password.';
  const size = length(value);
  if (size > 128) return 'Use no more than 128 characters.';
  if (!isNew) return '';
  if (size < 10) return 'Use at least 10 characters.';
  const folded = value.toLowerCase().replaceAll('ß', 'ss').replaceAll('ſ', 's');
  if (COMMON.has(folded)) return 'Choose a less common password.';
  return new Set(value).size < 5 ? 'Use at least 5 different characters, not repeated characters.' : '';
}

export function nameIssue(value) {
  const name = value.trim();
  if (!name) return 'Enter your full name.';
  if (length(name) > 200) return 'Use no more than 200 characters.';
  return /\p{L}/u.test(name) ? '' : 'Enter a name with at least one letter.';
}

export function councilIssue(value) {
  const name = value.trim();
  if (length(name) > 120) return 'Use no more than 120 characters.';
  return (name.match(/\p{L}/gu)?.length ?? 0) < 2 || !/^[\p{L}\p{M}\p{N} .,&'’()-]+$/u.test(name)
    ? 'Enter the issuing council name as printed on your certificate.' : '';
}

export function registrationIssue(value) {
  const number = value.trim();
  if (!number) return 'Enter the registration number printed on your certificate.';
  if (number.length > 75) return 'Use no more than 75 characters.';
  return !/^[a-z0-9][a-z0-9 ./()-]*$/i.test(number) || !/[0-9]/.test(number)
    ? 'Use the letters, digits, spaces and separators shown on your certificate. Include the number.' : '';
}
