#!/usr/bin/env python3
"""Gera o corpus FICTICIO dos relatos de atividade em espaco confinado (PET, NR-33).

Uso: python3 ferramentas/gera_corpus.py     (escreve corpus/messages.tsv, variants.tsv e unseen.tsv)

Todos os relatos foram escritos a mao para este trabalho. Nao sao dados de nenhuma empresa:
locais, pessoas e ocorrencias sao inventados. Cada relato tem duas respostas certas:
  risco  baixo | medio | alto
         baixo = PET completa, ou a falha foi corrigida antes de alguem entrar
         medio = a etapa falhou com a equipe dentro, mas ninguem se feriu nem passou mal
         alto  = a etapa falhou com gente dentro e houve exposicao real: mal-estar, lesao, choque, queda
  etapa  qual etapa da PET falhou: epi (EPI e a foto do EPI), nr33 (curso NR-33), gases (medicao de gases),
         vigia, bloqueio (bloqueio de energia), resgate (plano de resgate) ou nenhuma
Linha do TSV: idioma<TAB>risco<TAB>etapa<TAB>texto (o idioma e sempre pt).
  messages  126 relatos de treino (18 por etapa)
  variants   42 quase-copias de relatos de treino (pontuacao, uma palavra no inicio ou no fim)
  unseen     42 relatos novos, nunca aprendidos (6 por etapa)
"""
import os
import random

B, M, A = 'baixo', 'medio', 'alto'

TREINO = {
    'epi': [
        (B, 'A foto com o EPI não foi enviada no aplicativo; o supervisor percebeu antes da entrada e a equipe só entrou depois de mandar a foto.'),
        (B, 'O eletricista chegou sem a luva isolante e a entrada na caixa subterrânea foi adiada até a luva certa chegar.'),
        (B, 'Na conferência antes da entrada faltou o cinto paraquedista de um dos técnicos; trocaram o equipamento e só então desceram.'),
        (B, 'O capacete estava sem a jugular, o vigia barrou a descida e o trabalhador ajustou o EPI antes de entrar.'),
        (M, 'Durante o serviço na galeria de cabos um técnico tirou o capacete por alguns minutos por causa do calor; ninguém se machucou.'),
        (M, 'A foto do EPI foi enviada só depois que a equipe já estava dentro da câmara, mas todos usavam o equipamento completo.'),
        (M, 'O respirador de um dos trabalhadores estava com o filtro vencido; ele trabalhou meia hora assim até a troca, sem sintomas.'),
        (M, 'Um técnico desceu no poço de visita com botina comum em vez da botina de segurança; percebemos no meio do serviço.'),
        (M, 'O cinto paraquedista foi usado sem conectar o talabarte durante parte do trabalho no tanque, sem nenhuma queda.'),
        (M, 'A luva isolante tinha um pequeno furo e foi trocada no intervalo; o trabalho seguiu sem contato com partes energizadas.'),
        (M, 'Não enviaram a foto do EPI no aplicativo; o supervisor conferiu por vídeo no meio da atividade e estava tudo certo.'),
        (A, 'O técnico entrou na caixa espiral sem cinto paraquedista, escorregou na escada e só não caiu porque se segurou no corrimão.'),
        (A, 'Sem capacete dentro da galeria, o eletricista bateu a cabeça numa bandeja de cabos e precisou de atendimento médico.'),
        (A, 'O trabalhador desceu sem respirador no tanque de óleo, sentiu tontura com o cheiro forte e foi retirado às pressas.'),
        (A, 'Sem luva isolante, o eletricista encostou num terminal dentro da câmara transformadora e levou um choque no braço.'),
        (A, 'Nenhuma foto de EPI foi enviada e o técnico entrou de bermuda e sem botina; cortou a perna numa chapa dentro do duto.'),
        (A, 'O trabalhador entrou no tubo de sucção sem óculos de proteção e um respingo de produto químico atingiu o olho dele.'),
        (A, 'Desceu no poço de visita sem cinto nem trava-queda, o degrau quebrou e ele caiu de uns dois metros.'),
    ],
    'nr33': [
        (B, 'O certificado do curso NR-33 do vigia estava vencido; ele foi substituído por um colega capacitado antes da entrada.'),
        (B, 'Na checagem da PET apareceu um técnico sem o treinamento de espaço confinado; ele ficou de fora e a equipe entrou sem ele.'),
        (B, 'A reciclagem anual da NR-33 do supervisor venceu ontem; a PET só foi assinada depois que outro supervisor assumiu.'),
        (B, 'O ajudante novo ainda não tinha o curso NR-33, então ficou só na superfície organizando as ferramentas.'),
        (M, 'Descobrimos no meio do serviço que o curso NR-33 de um eletricista tinha vencido há duas semanas; ele saiu da galeria.'),
        (M, 'O supervisor de entrada assinou a PET com a capacitação de 40 horas vencida; o trabalho terminou sem ocorrências.'),
        (M, 'Um dos trabalhadores autorizados estava com a reciclagem atrasada e trabalhou a manhã toda dentro da câmara sem problemas.'),
        (M, 'O vigia nunca tinha feito o curso de NR-33, ficou no posto durante a atividade e ninguém precisou de ajuda.'),
        (M, 'O terceirizado entrou na caixa subterrânea sem comprovar o treinamento NR-33; só pedimos o certificado depois.'),
        (M, 'O certificado de capacitação para espaço confinado não estava no sistema; a equipe entrou e depois confirmou que estava vencido.'),
        (M, 'Um técnico sem treinamento substituiu o colega no meio do turno dentro do tanque e a atividade acabou sem incidentes.'),
        (A, 'O ajudante sem curso NR-33 entrou no duto para buscar uma ferramenta, não sabia usar o detector e passou mal lá dentro.'),
        (A, 'Com o treinamento vencido, o trabalhador ignorou o alarme do detector porque não sabia o que significava e desmaiou na galeria.'),
        (A, 'O vigia sem capacitação desceu para socorrer o colega e também ficou tonto; os dois foram retirados pelo resgate.'),
        (A, 'Trabalhador sem curso de espaço confinado entrou na caixa espiral sem conhecer os riscos e se feriu ao acionar uma comporta.'),
        (A, 'O supervisor sem a capacitação liberou a entrada sem saber ler a PET e o técnico precisou ser retirado às pressas.'),
        (A, 'Sem treinamento NR-33, o eletricista entrou sozinho no poço de visita e ficou preso quando a escada cedeu.'),
        (A, 'O terceirizado sem curso NR-33 tirou o respirador dentro do tanque achando que não precisava e foi hospitalizado.'),
    ],
    'gases': [
        (B, 'O detector de gás estava sem calibração; a medição foi refeita com outro aparelho e só depois a entrada foi liberada.'),
        (B, 'A medição de gases mostrou oxigênio baixo na câmara; a equipe ventilou por meia hora, mediu de novo e só então entrou.'),
        (B, 'Esqueceram de registrar a medição de gases na PET; o supervisor mandou medir de novo antes de qualquer pessoa descer.'),
        (B, 'O multigás acusou metano na caixa subterrânea antes da entrada; a atividade foi suspensa e remarcada para o dia seguinte.'),
        (M, 'A medição de gases foi feita só no início; ninguém mediu de novo depois do almoço, mas os valores do fim do dia estavam normais.'),
        (M, 'O detector pessoal de um técnico ficou sem bateria no meio do serviço na galeria e ele trabalhou vinte minutos sem monitoramento.'),
        (M, 'A ventilação forçada foi desligada por um tempo durante a soldagem no tanque e a medição continuou dentro do limite.'),
        (M, 'Mediram os gases só na boca do poço de visita, não no fundo; o trabalho foi concluído sem alteração.'),
        (M, 'O registro da medição de gases foi preenchido depois do serviço, com valores de memória.'),
        (M, 'O detector de gás usado estava com a calibração vencida há um mês e a equipe só percebeu no fim da atividade.'),
        (M, 'Não houve monitoramento contínuo de gases na câmara transformadora, só a medição inicial, e ninguém sentiu nada.'),
        (A, 'A equipe entrou no tubo de sucção sem medir os gases e o detector pessoal disparou com o oxigênio em 17%.'),
        (A, 'Sem medição de gases, o técnico desceu na caixa subterrânea, sentiu cheiro de ovo podre e desmaiou; foi retirado pelo guincho.'),
        (A, 'O monitor de gases indicou explosividade alta com o trabalhador dentro do tanque e a evacuação foi feita às pressas.'),
        (A, 'Entraram na galeria sem ventilação nem medição e dois trabalhadores tiveram dor de cabeça forte por monóxido de carbono.'),
        (A, 'A medição de gases não foi feita porque o detector estava quebrado; o eletricista passou mal dentro do poço de visita.'),
        (A, 'Com a ventilação desligada e sem monitoramento, o soldador perdeu os sentidos dentro do duto e foi resgatado.'),
        (A, 'Pularam a medição de gases na câmara; o alarme de H2S tocou e o trabalhador saiu tonto e vomitando.'),
    ],
    'vigia': [
        (B, 'O vigia escalado faltou; a entrada só aconteceu quando outro vigia chegou e assumiu o posto.'),
        (B, 'Na conferência da PET o vigia também estava escalado para descer; o supervisor separou as funções antes da entrada.'),
        (B, 'O rádio do vigia não funcionava; trocaram o rádio e testaram a comunicação antes de liberar a descida.'),
        (B, 'Ninguém tinha sido designado como vigia na PET; o supervisor indicou um e só então a equipe entrou.'),
        (M, 'O vigia saiu do posto por uns dez minutos para buscar água enquanto a equipe estava na galeria; nada aconteceu nesse tempo.'),
        (M, 'O vigia ficou no celular e perdeu o controle de quantas pessoas estavam dentro da câmara, mas todos saíram bem.'),
        (M, 'Durante o serviço o vigia foi chamado para carregar material e a caixa subterrânea ficou sem acompanhamento por um tempo.'),
        (M, 'O vigia acompanhava duas entradas ao mesmo tempo, em caixas diferentes, e não via nenhuma das duas o tempo todo.'),
        (M, 'A lista de entrada e saída não foi preenchida pelo vigia; no fim conferimos que ninguém ficou lá dentro.'),
        (M, 'O vigia trocou de turno sem passar as informações ao colega, que não sabia quem estava no tanque.'),
        (M, 'A comunicação por rádio com o vigia falhou por meia hora durante o trabalho no duto e ninguém percebeu na hora.'),
        (A, 'Sem vigia na entrada, o técnico desmaiou dentro da galeria e só foi encontrado vinte minutos depois por um colega.'),
        (A, 'O vigia abandonou o posto e um trabalhador ficou preso no poço de visita sem conseguir pedir ajuda.'),
        (A, 'Sem ninguém do lado de fora, o eletricista passou mal na câmara e saiu sozinho rastejando pela escada.'),
        (A, 'O vigia entrou no tanque para ajudar o colega e os dois ficaram sem ninguém na superfície quando a tampa caiu.'),
        (A, 'Não havia vigia e um caminhão estacionou sobre a tampa da caixa subterrânea com a equipe dentro.'),
        (A, 'O vigia estava dormindo no carro quando o técnico pediu socorro pelo rádio de dentro do duto.'),
        (A, 'Ninguém controlava a entrada e um segundo trabalhador desceu no tubo de sucção sem ser registrado e se feriu.'),
    ],
    'bloqueio': [
        (B, 'O cadeado de bloqueio do disjuntor não foi colocado; o supervisor percebeu antes da entrada e fez o bloqueio com etiqueta.'),
        (B, 'Faltou a etiqueta de bloqueio na chave seccionadora e a equipe esperou a etiquetagem antes de abrir a câmara.'),
        (B, 'A válvula de entrada do tanque estava fechada mas sem cadeado; colocaram o bloqueio antes de qualquer pessoa entrar.'),
        (B, 'O teste de ausência de tensão não foi feito; a descida foi adiada até o eletricista testar e aterrar o circuito.'),
        (M, 'O bloqueio de energia foi feito só em um dos dois circuitos da galeria; o outro estava desligado e ninguém mexeu nele.'),
        (M, 'A etiqueta de bloqueio caiu durante o serviço e ficou no chão até o fim da atividade, sem religamento.'),
        (M, 'O cadeado usado no bloqueio era de um colega que já tinha ido embora e a chave ficou com ele durante o trabalho.'),
        (M, 'O aterramento temporário foi retirado antes de todos saírem da câmara transformadora; ninguém encostou em nada.'),
        (M, 'A comporta foi bloqueada sem a etiqueta com o nome do responsável e o trabalho seguiu assim até o fim.'),
        (M, 'O bloqueio foi registrado na PET mas não conferido no painel; no fim vimos que estava correto.'),
        (M, 'No meio do serviço a operação perguntou se podia religar o circuito; o bloqueio não tinha etiqueta, mas não religaram.'),
        (A, 'O circuito não foi bloqueado e alguém religou o disjuntor com o eletricista dentro da câmara; ele levou um choque.'),
        (A, 'Sem bloqueio da válvula, entrou óleo quente no tanque com o técnico lá dentro e ele queimou as pernas.'),
        (A, 'A comporta não estava bloqueada e abriu durante a inspeção no tubo de sucção; a água subiu e a equipe saiu às pressas.'),
        (A, 'Sem cadeado nem etiqueta, o operador ligou o ventilador do duto com o trabalhador perto das pás e ele se machucou.'),
        (A, 'O cabo da galeria estava energizado porque o bloqueio foi feito no circuito errado; houve um arco elétrico perto do técnico.'),
        (A, 'Não houve bloqueio de energia na caixa subterrânea e o eletricista sofreu uma descarga ao cortar o cabo.'),
        (A, 'O sistema hidráulico não foi bloqueado e a tampa da caixa espiral se moveu, prensando a mão do trabalhador.'),
    ],
    'resgate': [
        (B, 'O tripé de resgate não estava no caminhão; a entrada foi adiada até o equipamento chegar e ser montado.'),
        (B, 'A PET estava sem o plano de resgate preenchido; o supervisor completou o plano com a equipe antes de liberar a entrada.'),
        (B, 'O telefone da equipe de resgate na PET estava errado; corrigimos e confirmamos o contato antes de descer.'),
        (B, 'O guincho do tripé falhou no teste antes da entrada; trocaram o guincho e só depois a equipe entrou.'),
        (M, 'O tripé foi montado, mas o trabalhador não ficou conectado ao cabo do guincho durante parte do serviço no poço.'),
        (M, 'A equipe de resgate estava a quarenta minutos do local durante a atividade, longe do tempo previsto no plano.'),
        (M, 'A maca de resgate ficou no outro caminhão enquanto a equipe trabalhava na galeria, sem precisar ser usada.'),
        (M, 'O plano de resgate previa saída pela tampa norte, que estava bloqueada por carros; ninguém percebeu até o fim.'),
        (M, 'Ninguém na equipe sabia operar o guincho do tripé durante o serviço no tanque, mas não houve emergência.'),
        (M, 'O plano de resgate não considerava o espaço apertado do duto e a maca não passaria pela abertura.'),
        (M, 'O cilindro de ar do kit de resgate estava vazio durante toda a atividade na câmara e ninguém conferiu.'),
        (A, 'O técnico desmaiou no poço de visita e não havia tripé nem guincho; levaram quarenta minutos para tirá-lo.'),
        (A, 'Não existia plano de resgate: quando o trabalhador desmaiou, o colega desceu atrás dele sem proteção e acabou intoxicado.'),
        (A, 'O trabalhador quebrou a perna dentro da caixa espiral e não havia maca nem rota de resgate; a retirada demorou duas horas.'),
        (A, 'O resgate foi improvisado com corda comum quando o eletricista passou mal na galeria e a corda arrebentou.'),
        (A, 'Sem equipe de resgate disponível, o técnico preso no duto esperou uma hora pelos bombeiros.'),
        (A, 'O guincho do tripé travou na hora de retirar o trabalhador desacordado do tanque, pois nunca tinha sido testado.'),
        (A, 'Ninguém sabia o que fazer quando o soldador caiu dentro do tubo de sucção; não havia plano de resgate.'),
    ],
    'nenhuma': [
        (B, 'Todas as etapas da PET foram cumpridas na caixa subterrânea: foto do EPI enviada, gases medidos, vigia no posto e bloqueio feito.'),
        (B, 'PET completa na galeria de cabos, equipe com curso NR-33 em dia e plano de resgate com tripé montado; serviço sem ocorrências.'),
        (B, 'Entrada na câmara transformadora com medição contínua de gases, circuito bloqueado e etiquetado; atividade concluída normalmente.'),
        (B, 'Inspeção do tanque feita com a PET assinada, vigia acompanhando a entrada e equipe de resgate de prontidão.'),
        (B, 'Tudo conferido antes de descer no poço de visita: EPI com foto, oxigênio em 20,9% e guincho testado; trabalho tranquilo.'),
        (B, 'Manutenção no duto de ventilação com todas as etapas da permissão cumpridas e nenhuma ocorrência registrada.'),
        (B, 'Equipe treinada, gases medidos a cada hora e vigia com rádio; a limpeza da caixa espiral terminou no horário.'),
        (B, 'A PET foi preenchida completa e conferida pelo supervisor; a troca de cabo na galeria ocorreu sem problemas.'),
        (B, 'Bloqueio e etiquetagem feitos, ventilação ligada e detector calibrado; inspeção no tubo de sucção concluída com segurança.'),
        (B, 'Atividade padrão na câmara subterrânea, todas as verificações da permissão de entrada em dia e ninguém se feriu.'),
        (B, 'Fotos do EPI no aplicativo, certificados NR-33 válidos e plano de resgate revisado; a entrada no tanque correu bem.'),
        (B, 'Serviço de emenda de cabos na caixa subterrânea com vigia, medição de gases e tripé montado, sem nenhum incidente.'),
        (B, 'Checklist da PET cem por cento cumprido antes e durante a inspeção do poço de visita.'),
        (B, 'A equipe seguiu toda a permissão de entrada: bloqueio conferido, gases normais e comunicação com o vigia o tempo todo.'),
        (B, 'Limpeza do reservatório da subestação feita com todas as etapas da PET e equipe de resgate no local.'),
        (B, 'Entrada na galeria liberada após medição de gases, bloqueio de energia e conferência dos EPIs; trabalho concluído sem alterações.'),
        (B, 'Nada fora do padrão na atividade da câmara transformadora: PET completa, todos treinados e vigia presente.'),
        (B, 'Inspeção mensal da caixa espiral realizada conforme a PET, com resgate de prontidão e monitoramento contínuo de gases.'),
    ],
}

INEDITOS = {
    'epi': [
        (B, 'O trabalhador estava sem protetor auricular e sem óculos; o supervisor só liberou a descida depois que ele pegou os EPIs.'),
        (B, 'Na imagem mandada pelo aplicativo o trabalhador aparecia sem capacete; ele se equipou de novo e só desceu depois de outra imagem.'),
        (M, 'Um técnico ficou sem luvas durante parte da limpeza do tanque e lavou as mãos depois; nenhum ferimento.'),
        (M, 'O capacete de um eletricista estava com a validade vencida e foi usado assim durante toda a inspeção da galeria.'),
        (A, 'O técnico entrou no duto sem máscara de proteção e inalou poeira de fibra; teve falta de ar e foi levado ao hospital.'),
        (A, 'Sem trava-queda, o trabalhador perdeu o apoio na escada da caixa espiral e caiu, fraturando o pulso.'),
    ],
    'nr33': [
        (B, 'O técnico escalado não tinha o curso de espaço confinado; trocamos por um colega treinado antes de abrir a tampa.'),
        (B, 'A capacitação NR-33 do vigia não aparecia no sistema; a entrada esperou a confirmação do RH de que estava válida.'),
        (M, 'Dois trabalhadores com a reciclagem NR-33 vencida fizeram a limpeza da câmara e não houve ocorrências.'),
        (M, 'O supervisor não tinha o curso de 40 horas e assinou a permissão mesmo assim; o serviço terminou normalmente.'),
        (A, 'O estagiário sem curso NR-33 desceu no poço sem saber dos riscos, entrou em pânico lá dentro e se feriu tentando sair.'),
        (A, 'Trabalhador sem treinamento de espaço confinado mexeu no equipamento errado dentro da câmara e sofreu queimaduras.'),
    ],
    'gases': [
        (B, 'O detector multigás não ligou na hora; a equipe esperou outro aparelho, mediu a atmosfera e só então entrou no duto.'),
        (M, 'A medição de gases da tarde foi pulada no tanque, mas o detector pessoal não acusou nada durante o serviço.'),
        (M, 'A ventilação da galeria ficou desligada uma hora por falta de gerador e os gases continuaram dentro do limite.'),
        (A, 'Ninguém mediu os gases antes de abrir o poço; o técnico respirou gás acumulado e caiu desacordado no fundo.'),
        (A, 'O detector apitou por oxigênio baixo dentro da câmara e o trabalhador saiu com falta de ar e confuso.'),
        (A, 'Entraram no tubo de sucção sem nova medição de gases e um vazamento fez dois técnicos passarem mal.'),
    ],
    'vigia': [
        (B, 'O vigia ainda não tinha chegado ao local; a equipe aguardou do lado de fora até ele assumir o posto.'),
        (M, 'O vigia se afastou para atender uma ligação enquanto o técnico estava no poço; voltou em cinco minutos.'),
        (M, 'Não houve registro de quem entrou e saiu da galeria porque o vigia esqueceu a prancheta.'),
        (M, 'O vigia foi substituído por um colega da operação durante o almoço, sem avisar a equipe que estava no tanque.'),
        (A, 'O vigia saiu para tomar café e o trabalhador que passou mal dentro da caixa subterrânea ficou sem socorro.'),
        (A, 'Sem vigia na boca do duto, ninguém percebeu que o técnico tinha parado de responder pelo rádio até ele ser achado caído.'),
    ],
    'bloqueio': [
        (B, 'A chave estava sem cadeado no painel; o eletricista colocou o cadeado e a etiqueta antes de liberar a entrada.'),
        (M, 'O bloqueio da comporta foi feito, mas a etiqueta estava com o nome de outra equipe durante todo o trabalho.'),
        (M, 'A operação manobrou um circuito vizinho com a equipe na galeria; o circuito bloqueado não foi afetado.'),
        (A, 'Sem bloqueio, a bomba de drenagem ligou sozinha com o técnico dentro do reservatório e puxou a perna dele.'),
        (A, 'O disjuntor não estava bloqueado e foi religado por engano; o eletricista na câmara sofreu um choque elétrico.'),
        (A, 'A válvula de vapor não foi bloqueada e abriu com a equipe dentro do tanque, causando queimaduras.'),
    ],
    'resgate': [
        (B, 'O plano de resgate da PET era de outra câmara; o supervisor refez o plano antes de liberar a descida.'),
        (M, 'O tripé de resgate foi montado longe da abertura e não serviria numa emergência; o serviço terminou sem problemas.'),
        (M, 'A equipe de resgate saiu para outra ocorrência no meio da atividade e o poço ficou sem cobertura por uma hora.'),
        (M, 'O cinto de resgate não tinha argola para o guincho e ninguém percebeu durante o trabalho na galeria.'),
        (A, 'O trabalhador passou mal dentro do tanque e o resgate demorou porque não havia guincho nem maca no local.'),
        (A, 'Sem plano de resgate, a equipe tentou puxar o colega desacordado pela abertura estreita do duto e ele se feriu mais.'),
    ],
    'nenhuma': [
        (B, 'Troca de isoladores na câmara subterrânea com a permissão de entrada completa e nenhum desvio encontrado.'),
        (B, 'Todos os itens da PET conferidos pelo supervisor antes da descida no poço; a inspeção terminou sem problemas.'),
        (B, 'A equipe entrou no tanque com gases medidos, energia bloqueada, vigia atento e resgate preparado; tudo correu bem.'),
        (B, 'Reparo no duto concluído seguindo cada etapa da permissão, com fotos de EPI enviadas e certificados em dia.'),
        (B, 'Vistoria da galeria feita de acordo com a PET, monitoramento de gases ligado o tempo todo e sem ocorrências.'),
        (B, 'Atividade rotineira no tubo de sucção com bloqueio, vigia e plano de resgate em ordem; ninguém se machucou.'),
    ],
}

# as variantes: (indice do relato de treino, mudanca). Mesmo equilibrio de risco dos ineditos.
VARIANTES = {
    'epi': [(0, 'inicio'), (3, 'fim'), (4, 'exclama'), (7, 'inicio'), (12, 'fim'), (15, 'exclama')],
    'nr33': [(1, 'fim'), (2, 'inicio'), (5, 'exclama'), (8, 'fim'), (11, 'inicio'), (16, 'exclama')],
    'gases': [(1, 'exclama'), (4, 'inicio'), (6, 'fim'), (11, 'fim'), (12, 'inicio'), (17, 'exclama')],
    'vigia': [(0, 'fim'), (4, 'inicio'), (5, 'exclama'), (9, 'fim'), (11, 'exclama'), (13, 'inicio')],
    'bloqueio': [(3, 'inicio'), (5, 'fim'), (9, 'exclama'), (11, 'inicio'), (13, 'fim'), (16, 'exclama')],
    'resgate': [(0, 'exclama'), (4, 'fim'), (7, 'inicio'), (8, 'exclama'), (11, 'fim'), (14, 'inicio')],
    'nenhuma': [(0, 'inicio'), (3, 'fim'), (6, 'exclama'), (9, 'inicio'), (12, 'fim'), (15, 'exclama')],
}


def muda(texto, como):
    if como == 'inicio':
        return 'Relato: ' + texto[0].lower() + texto[1:] if not texto.startswith(('PET', 'NR')) else 'Relato: ' + texto
    if como == 'fim':
        return texto + ' Registrado na PET.'
    return texto[:-1] + '!'


def linhas(dic):
    out = [(etapa, r, t) for etapa, itens in dic.items() for r, t in itens]
    return out


def escreve(nome, itens, semente):
    random.Random(semente).shuffle(itens)   # as etapas misturadas, como chegariam no dia a dia
    with open(os.path.join('corpus', nome), 'w', encoding='utf-8') as f:
        for etapa, risco, texto in itens:
            f.write('pt\t%s\t%s\t%s\n' % (risco, etapa, texto))
    return len(itens)


if __name__ == '__main__':
    os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    treino = linhas(TREINO)
    variantes = [(e, TREINO[e][i][0], muda(TREINO[e][i][1], como)) for e, vs in VARIANTES.items() for i, como in vs]
    ineditos = linhas(INEDITOS)
    print('messages', escreve('messages.tsv', treino, 33))
    print('variants', escreve('variants.tsv', variantes, 34))
    print('unseen  ', escreve('unseen.tsv', ineditos, 35))
