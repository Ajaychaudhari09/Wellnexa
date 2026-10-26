import AuthForm from '../../components/AuthForm';

export const metadata = { title: 'Log in | WellNexa AI' };

export default function LoginPage() {
  return <AuthForm initialMode="login" />;
}
