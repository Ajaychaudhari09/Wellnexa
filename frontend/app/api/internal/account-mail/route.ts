import { createTransport } from 'nodemailer';
import { handleAccountMail } from '../../../../src/server/account-mail.mjs';

export const runtime = 'nodejs';
export const maxDuration = 20;

export async function POST(request: Request) {
  return handleAccountMail(request, {
    key: process.env.WELLNEXA_MAIL_SHARED_KEY ?? '',
    origin: process.env.WELLNEXA_MAIL_FRONTEND_URL ?? '',
    user: process.env.GMAIL_USER ?? '',
    appPassword: (process.env.GMAIL_APP_PASSWORD ?? '').replace(/\s/g, ''),
    async send(mail, user, pass) {
      const smtp = createTransport({
        host: 'smtp.gmail.com', port: 465, secure: true, auth: { user, pass },
        connectionTimeout: 5000, greetingTimeout: 5000, socketTimeout: 9000,
        disableFileAccess: true, disableUrlAccess: true,
        tls: { minVersion: 'TLSv1.2', rejectUnauthorized: true },
      });
      const delivered = await smtp.sendMail(mail);
      return delivered.accepted.length === 1;
    },
  });
}
