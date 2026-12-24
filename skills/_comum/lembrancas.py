# GUARDAR, PROCURAR E ESQUECER numa memória (model/lembrancas/memoria.py), para as skills memoria e dev_rag.
# Com a conversa ou a tarefa num modelo da nuvem, o que é particular não aparece em resultado nem em erro, e mudar ou apagar o
# que já existe pede confirmação no PC.

import contexto_agente

from . import controle

ERROS = (PermissionError, RuntimeError, OSError, ValueError, KeyError, controle.Bloqueado)


def aberta(m):
    if not contexto_agente.local.get():
        raise PermissionError("a memória só é usada na conversa com quem está neste PC")
    if m is None:
        raise RuntimeError("a memória está desligada")
    return m


def guardar(m, texto, tipo, particular):
    """(item, "nova" | "atualizada"). O modelo da nuvem não fica sabendo que já havia uma parecida: para ele é sempre "nova"."""
    m = aberta(m)
    if not contexto_agente.nuvem.get():
        return m.adicionar(texto, tipo, particular=particular)
    item, como = m.adicionar(texto, tipo, particular=particular, trocar=False)
    if como == "parecida":
        controle.confirmarMemoria("trocar uma lembrança", f"Tirar: {item['texto']}\n\nPôr: {texto}")
        item = m.editar(item["id"], texto, tipo, se=item["texto"])
    return item, "nova"


def buscar(m, consulta):
    nuvem = contexto_agente.nuvem.get()
    try:
        achadas = aberta(m).buscar(consulta, k=8, minimo=0.25, nuvem=nuvem)
        ligadas = m.ligadas(achadas, 4, nuvem=nuvem)
    except (PermissionError, RuntimeError, OSError) as erro:
        return f"Não fiz: {erro}."
    if not achadas:
        return "Não lembro de nada sobre isso."
    def linha(i):                # na nuvem vai sem o número: os que faltam mostrariam que há outras
        return i["texto"] if nuvem else f"#{i['id']} {i['texto']}"
    return "\n".join([linha(i) for i, _ in achadas] + [f"(relacionada) {linha(i)}" for i, _ in ligadas])


def esquecer(m, consulta):
    nuvem = contexto_agente.nuvem.get()
    try:
        achadas = [i for i, _ in aberta(m).buscar(consulta, k=8, minimo=0.4, nuvem=nuvem)]
        if not achadas:
            return "Não achei nenhuma lembrança sobre isso, então não apaguei nada."
        # o resumo de uma conversa fala de várias coisas: só sai se pediram a conversa
        item = achadas[0] if "conversa" in str(consulta).lower() else next((i for i in achadas if i["tipo"] != "conversa"), achadas[0])
        if nuvem:
            controle.confirmarMemoria("apagar uma lembrança", f"Esquecer: {item['texto']}")
        m.apagar(item["id"], se=item["texto"])
    except ERROS as erro:
        return f"Não fiz: {erro}."
    resumos = [] if nuvem or item["tipo"] == "conversa" else [i["texto"] for i in achadas if i["tipo"] == "conversa"]
    return f"Esqueci: {item['texto']}" + (
        f"\nO resumo de uma conversa ainda pode falar disso, e só sai se a pessoa pedir: {resumos[0]}" if resumos else "")
