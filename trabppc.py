import threading
import time
import collections
import statistics
import sys

# Função principal da simulação
def run_simulation(simulation_id, output_file):
    # Estruturas sincronizadas (reiniciadas a cada simulação)
    lock = threading.Lock()
    queues = {
        'LS': collections.deque(),
        'LT': collections.deque(),
        'RT': collections.deque(),
        'RS': collections.deque(),
    }
    last_triple_served = None
    last_single_served = 'RS'
    last_transfer_single = 'RS'
    skiers_done = False
    transported_skiers = []
    chair_departures = 0
    total_seats_available = 0
    total_seats_occupied = 0
    skier_id_counter = 0
    start_time = time.time()
    running = True

    class Skier:
        def __init__(self, skier_id):
            self.id = skier_id
            self.history = []
            self.queue_entry_times = {}
            
        def enter_queue(self, queue_name):
            entry_time = time.time()
            self.queue_entry_times[queue_name] = entry_time
            self.history.append((queue_name, entry_time, None))
            
        def exit_queue(self, queue_name):
            exit_time = time.time()
            if queue_name in self.queue_entry_times:
                entry_time = self.queue_entry_times.pop(queue_name)
                for i, (q, start, end) in enumerate(self.history):
                    if q == queue_name and end is None:
                        self.history[i] = (queue_name, start, exit_time)
                        break

    def choose_queue():
        with lock:
            sizes = {q: len(queues[q]) for q in queues}
            ls, lt, rt, rs = sizes['LS'], sizes['LT'], sizes['RT'], sizes['RS']
            
            if ls < 2 * lt and ls < 2 * rt and ls < rs:
                return 'LS'
            if rs < 2 * lt and rs < 2 * rt and rs <= ls:
                return 'RS'
            return 'LT' if lt <= rt else 'RT'

    def create_skiers(total_skiers):
        nonlocal skier_id_counter, skiers_done
        for i in range(total_skiers):
            skier = Skier(skier_id_counter)
            skier_id_counter += 1
            
            chosen_queue = choose_queue()
            with lock:
                queues[chosen_queue].append(skier)
                skier.enter_queue(chosen_queue)
                # Reduzindo output para melhor desempenho
                print(f"Esquiador {skier.id} entrou na fila {chosen_queue}")
            
            time.sleep(1)  # Intervalo de 1 segundo
        
        skiers_done = True
        print("\n✅ Todos os esquiadores foram criados\n")

    def transfer_remaining():
        nonlocal last_transfer_single
        with lock:
            for qname in ['LT', 'RT']:
                while 0 < len(queues[qname]) < 3:
                    skier = queues[qname].popleft()
                    skier.exit_queue(qname)
                    
                    new_queue = 'RS' if last_transfer_single == 'LS' else 'LS'
                    last_transfer_single = new_queue
                    
                    queues[new_queue].append(skier)
                    skier.enter_queue(new_queue)
                    # print(f"Esquiador {skier.id} transferido de {qname} para {new_queue}")

    def load_chair():
        nonlocal last_triple_served, last_single_served
        nonlocal chair_departures, total_seats_available, total_seats_occupied

        with lock:
            skiers = []

            lt_ready = len(queues['LT']) >= 3
            rt_ready = len(queues['RT']) >= 3

            if lt_ready or rt_ready:
                # Priorizar alternância de LT e RT
                if last_triple_served != 'LT' and lt_ready:
                    triple_queue = 'LT'
                elif last_triple_served != 'RT' and rt_ready:
                    triple_queue = 'RT'
                else:
                    triple_queue = 'LT' if lt_ready else 'RT'

                last_triple_served = triple_queue

                # Pega 3 da tripla
                for _ in range(3):
                    if queues[triple_queue]:
                        skier = queues[triple_queue].popleft()
                        skier.exit_queue(triple_queue)
                        skiers.append(skier)

                # Pega 1 da single alternada
                single_queue = 'RS' if last_single_served == 'LS' else 'LS'
                if queues[single_queue]:
                    skier = queues[single_queue].popleft()
                    skier.exit_queue(single_queue)
                    skiers.append(skier)
                    last_single_served = single_queue
                elif queues['LS' if single_queue == 'RS' else 'RS']:
                    other_queue = 'LS' if single_queue == 'RS' else 'RS'
                    if queues[other_queue]:
                        skier = queues[other_queue].popleft()
                        skier.exit_queue(other_queue)
                        skiers.append(skier)
                        last_single_served = other_queue

            else:
                # Nenhuma tripla disponível — atender apenas singles
                count = 0
                current_single = 'RS' if last_single_served == 'LS' else 'LS'

                while count < 4:
                    if queues[current_single]:
                        skier = queues[current_single].popleft()
                        skier.exit_queue(current_single)
                        skiers.append(skier)
                        last_single_served = current_single
                        count += 1
                    else:
                        current_single = 'LS' if current_single == 'RS' else 'RS'
                        if not queues[current_single]:
                            break

            # Validação: não partir com menos de 3 se houver singles
            if len(skiers) < 3 and (queues['LS'] or queues['RS']):
                for skier in skiers:
                    previous_queue = skier.history[-1][0]
                    queues[previous_queue].appendleft(skier)
                    # Recupera o tempo de entrada original
                    skier.queue_entry_times[previous_queue] = skier.history[-1][1]
                return

            if skiers:
                transported_skiers.extend(skiers)
                total_seats_available += 4
                total_seats_occupied += len(skiers)
                chair_departures += 1
                print(f"🚡 Elevador partiu com {len(skiers)} esquiadores")
                
        if skiers_done:
            transfer_remaining()

    def elevator():
        nonlocal running
        while running:
            with lock:
                empty = all(len(queues[q]) == 0 for q in queues)
                if skiers_done and empty:
                    running = False
                    break
            
            load_chair()
            time.sleep(5)  # Respeitar o ciclo de 5 segundos

    def calculate_statistics():
        nonlocal output_file
        
        if not transported_skiers:
            print("Nenhum esquiador foi transportado")
            return
        
        utilization = total_seats_occupied / total_seats_available if total_seats_available > 0 else 0
        
        wait_times = {q: [] for q in ['LS', 'LT', 'RT', 'RS']}
        total_wait_times = []
        
        for skier in transported_skiers:
            total_skier_wait = 0
            for queue_name, entry, exit in skier.history:
                if exit is not None:
                    wait = exit - entry
                    wait_times[queue_name].append(wait)
                    total_skier_wait += wait
            total_wait_times.append(total_skier_wait)
        
        avg_total = statistics.mean(total_wait_times) if total_wait_times else 0
        avg_per_queue = {}
        for q in ['LS', 'LT', 'RT', 'RS']:
            if wait_times[q]:
                avg_per_queue[q] = statistics.mean(wait_times[q])
            else:
                avg_per_queue[q] = 0
        
        # Salvando resultados no arquivo
        with open(output_file, "a") as f:
            f.write(f"\n{'='*50}\n")
            f.write(f"SIMULAÇÃO {simulation_id} - RESULTADOS FINAIS\n")
            f.write(f"{'='*50}\n")
            f.write(f"Total de partidas: {chair_departures}\n")
            f.write(f"Total de assentos disponíveis: {total_seats_available}\n")
            f.write(f"Total de assentos ocupados: {total_seats_occupied}\n")
            f.write(f"Taxa de aproveitamento: {utilization:.2%}\n")
            f.write(f"Tempo médio total na fila: {avg_total:.2f} segundos\n")
            f.write("\nTempos médios por fila:\n")
            for q in ['LS', 'LT', 'RT', 'RS']:
                f.write(f"  {q}: {avg_per_queue[q]:.2f} segundos\n")
            f.write(f"{'='*50}\n")
        
        # Exibindo no console também
        print(f"\n{'='*50}")
        print(f"SIMULAÇÃO {simulation_id} - RESULTADOS FINAIS")
        print(f"{'='*50}")
        print(f"Total de partidas: {chair_departures}")
        print(f"Total de assentos disponíveis: {total_seats_available}")
        print(f"Total de assentos ocupados: {total_seats_occupied}")
        print(f"Taxa de aproveitamento: {utilization:.2%}")
        print(f"Tempo médio total na fila: {avg_total:.2f} segundos")
        print("\nTempos médios por fila:")
        for q in ['LS', 'LT', 'RT', 'RS']:
            print(f"  {q}: {avg_per_queue[q]:.2f} segundos")
        print(f"{'='*50}")

    # Configuração da simulação
    print(f"\n{'='*50}")
    print(f"INICIANDO SIMULAÇÃO {simulation_id}")
    print(f"{'='*50}")
    print("Configuração:")
    print("- 120 esquiadores sendo criados (1 por segundo)")
    print("- Elevador opera a cada 5 segundos")
    print("- Tempo esperado de execução: ~2.5 minutos\n")
    
    # Iniciar threads
    elevator_thread = threading.Thread(target=elevator)
    elevator_thread.start()
    
    # Criar esquiadores em thread separada
    skier_thread = threading.Thread(target=create_skiers, args=(120,))
    skier_thread.start()
    
    # Monitorar execução
    try:
        while running:
            time.sleep(1)
            with lock:
                q_status = ", ".join([f"{q}:{len(queues[q])}" for q in queues])
            print(f"Status: [{q_status}] | Partidas: {chair_departures} | Tempo: {time.time()-start_time:.1f}s", end='\r')
    except KeyboardInterrupt:
        running = False
        print("\nSimulação interrompida pelo usuário")
    
    # Aguardar término
    skier_thread.join()
    elevator_thread.join()
    
    calculate_statistics()
    
    elapsed = time.time() - start_time
    print(f"\nTempo total de execução: {elapsed:.2f} segundos")

# Executar 5 simulações e salvar em arquivo
if __name__ == "__main__":
    output_file = "resultados_simulacoes.txt"
    
    # Limpar arquivo de resultados anterior
    open(output_file, "w").close()
    
    for i in range(1, 6):
        run_simulation(i, output_file)
        # Resetar stdout para evitar problemas
        sys.stdout.flush()
        # Pequena pausa entre simulações
        time.sleep(2)
    
    print("\nTodas as simulações foram concluídas!")
    print(f"Resultados salvos em: {output_file}")