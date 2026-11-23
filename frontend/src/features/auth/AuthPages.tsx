import { useState, type FormEvent, type ReactNode } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router'
import { Button, TextField } from '../../components/Field'
import { Wordmark } from '../../components/Header'
import { SegmentedControl } from '../../components/SegmentedControl'
import { useLogin, useMe, useRegister } from './useAuth'

type Role = 'student' | 'faculty' | 'researcher'
const ROLES = [
  { value: 'student', label: 'Student' },
  { value: 'faculty', label: 'Faculty' },
  { value: 'researcher', label: 'Researcher' },
] as const

function useReturnTo() {
  const state = useLocation().state as { from?: string } | null
  return state?.from && state.from !== '/signin' ? state.from : '/'
}

function AuthLayout({
  title,
  children,
  footer,
}: {
  title: string
  children: ReactNode
  footer: ReactNode
}) {
  return (
    <main className="mx-auto flex min-h-dvh w-full max-w-sm flex-col justify-center px-4 py-12">
      <div className="mb-10 text-center">
        <span>
          <Wordmark size="text-[40px]" />
        </span>
        <p className="mt-2 type-meta text-muted">The Chanakya University research commons</p>
      </div>
      <h1 className="mb-6 type-title">{title}</h1>
      {children}
      <p className="mt-8 text-center type-meta text-muted">{footer}</p>
    </main>
  )
}

function FormError({ error }: { error: Error | null }) {
  if (!error) return null
  return (
    <p role="alert" className="type-meta text-danger">
      {error.message}
    </p>
  )
}

export function SignInPage() {
  const me = useMe()
  const login = useLogin()
  const navigate = useNavigate()
  const returnTo = useReturnTo()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')

  if (me.data) return <Navigate to={returnTo} replace />

  const submit = (e: FormEvent) => {
    e.preventDefault()
    login.mutate({ email, password }, { onSuccess: () => navigate(returnTo, { replace: true }) })
  }

  return (
    <AuthLayout
      title="Sign in"
      footer={
        <>
          New to Delve?{' '}
          <Link to="/signup" className="font-medium text-gold-text">
            Create an account
          </Link>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-4">
        <TextField
          label="Email"
          type="email"
          autoComplete="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <TextField
          label="Password"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <FormError error={login.error} />
        <Button type="submit" loading={login.isPending} className="w-full">
          Sign in
        </Button>
      </form>
    </AuthLayout>
  )
}

export function SignUpPage() {
  const me = useMe()
  const register = useRegister()
  const navigate = useNavigate()
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState<Role>('student')

  if (me.data) return <Navigate to="/" replace />

  const submit = (e: FormEvent) => {
    e.preventDefault()
    register.mutate(
      { name, email, password, role },
      { onSuccess: () => navigate('/onboarding', { replace: true }) },
    )
  }

  return (
    <AuthLayout
      title="Create your account"
      footer={
        <>
          Already a member?{' '}
          <Link to="/signin" className="font-medium text-gold-text">
            Sign in
          </Link>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-4">
        <div className="space-y-1.5">
          <span className="block type-meta font-medium text-muted">I am a</span>
          <SegmentedControl<Role> label="Role" value={role} options={ROLES} onChange={setRole} />
        </div>
        <TextField
          label="Full name"
          autoComplete="name"
          required
          maxLength={80}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <TextField
          label="University email"
          type="email"
          autoComplete="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <TextField
          label="Password"
          type="password"
          autoComplete="new-password"
          required
          minLength={8}
          placeholder="At least 8 characters"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <FormError error={register.error} />
        <Button type="submit" loading={register.isPending} className="w-full">
          Create account
        </Button>
      </form>
    </AuthLayout>
  )
}
