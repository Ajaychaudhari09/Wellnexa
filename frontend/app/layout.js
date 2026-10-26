import '../styles/globals.css';
import AppShell from '../components/AppShell';

export const metadata = { title: 'WellNexa AI | Your health, in one place', description: 'Organize health records, daily routines, appointments, nutrition, activity, and wellbeing in one personal health space.' };

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body><AppShell>{children}</AppShell></body>
    </html>
  );
}
