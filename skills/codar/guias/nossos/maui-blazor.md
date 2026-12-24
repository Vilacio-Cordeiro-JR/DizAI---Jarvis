# .NET MAUI e Blazor (incluindo Blazor Hybrid)

- **Componentes compartilhados** numa Razor Class Library, sem nada de plataforma. O que muda entre app e web entra por uma interface injetada (ex.: `ISettingsStore`).
- **Fora do ciclo do Blazor** (evento de WebSocket, timer), atualize com `await InvokeAsync(StateHasChanged)`.
- **Quem assina, cancela:** `@implements IDisposable` e tire os eventos no `Dispose`. É o vazamento mais comum.
- **`async void`** só em manipulador de evento de plataforma, com try/catch. No resto, `async Task`. Nunca `.Result` nem `.Wait()`.
- **JS interop** só a partir de `OnAfterRenderAsync(firstRender)`. Solte os `IJSObjectReference`.
- **Listas:** `@key` com um id estável, e `Virtualize` quando são longas.
- **Parâmetros** são de quem chama: não os altere dentro do componente. Avise pelo `EventCallback`.
- **HTML de fora:** o Razor já escapa. `MarkupString` só com conteúdo que você mesmo gerou e escapou.
- **Tempo de vida:** no Blazor Server, `Scoped` vive por circuito, e `Singleton` é dividido entre todos os usuários. No Hybrid, há um usuário só.
- **MAUI:** a interface só muda na thread principal (`MainThread.BeginInvokeOnMainThread`). Segredos em `SecureStorage`, não em `Preferences`.
- **Android:** `localhost` é o próprio aparelho; no emulador, o PC é `10.0.2.2`. HTTP sem TLS é bloqueado por padrão.
- **Compile o alvo que mudou:** `dotnet build -f <tfm>`, com o tfm do `.csproj`. Teste a lógica numa biblioteca comum, sem o MAUI.
