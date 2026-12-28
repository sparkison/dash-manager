import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Loader2 } from "lucide-react"
import { useState } from "react"

import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { api } from "@/lib/api"

export function LogInForm() {
  const qc = useQueryClient()
  const [password, setPassword] = useState("")
  const logIn = useMutation({ mutationFn: () => api.logIn(password), onSuccess: (s) => qc.setQueryData(["session"], s) })

  return (
    <form
      className="mx-auto flex w-full max-w-xs flex-col gap-3 py-16"
      onSubmit={(e) => {
        e.preventDefault()
        if (password) logIn.mutate()
      }}
    >
      <h1 className="text-center text-lg font-semibold">Manage dashboards</h1>
      <Input
        type="password"
        autoComplete="current-password"
        placeholder="Password"
        aria-label="Password"
        autoFocus
        value={password}
        onChange={(e) => setPassword(e.target.value)}
      />
      {logIn.isError && (
        <p role="alert" className="text-sm text-destructive">
          {logIn.error.message}
        </p>
      )}
      <Button type="submit" disabled={!password || logIn.isPending}>
        {logIn.isPending && <Loader2 className="animate-spin" />} Log in
      </Button>
    </form>
  )
}
