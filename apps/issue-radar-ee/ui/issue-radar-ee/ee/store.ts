/** Issue Radar EE: `useAppDispatch` for the chatSlice shim's thunks (`.unwrap()` kept). */
type Thunk<T> = () => Promise<T>

export function useAppDispatch() {
  return <T,>(thunk: Thunk<T>) => {
    const run = thunk()
    return { unwrap: () => run }
  }
}
