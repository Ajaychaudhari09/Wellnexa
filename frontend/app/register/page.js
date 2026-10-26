import AuthForm from '../../components/AuthForm';

export const metadata = { title: 'Create account | WellNexa AI' };

export default function RegisterPage() {
  return <AuthForm initialMode="register" />;
}
