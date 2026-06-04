"""
2D MediaPipe 기반 Pose → EMG 추론 스크립트

기존 MIA 데이터셋의 joints2d 또는 joints3d(xy만 추출)를 사용하여
2D 모델로 EMG를 추론하고 결과를 저장합니다.

사용법:
    cd ~/projects
    conda activate mia
    PYTHONPATH=. python musclesinaction/inference_scripts/inference_2d_posetoemg.py \
        --name test_2d_posetoemg \
        --resume pretrained-checkpoints/generalization_new_cond_clean_posetoemg/model_100.pth \
        --data_path_val musclesinaction/ablation/datasetsplits/val.txt
"""

import numpy as np
import torch
import time
import os
import sys
import random
import tqdm
import argparse
import matplotlib.pyplot as plt

sys.path.insert(0, '.')

import musclesinaction.models.modelposetoemg as transmodelposetoemg
import musclesinaction.dataloader.data_mediapipe as data_mediapipe
import musclesinaction.configs.args as config_args


def load_model_2d(model_path, device):
    """2D 모델 로드 (3D 가중치 자동 변환)"""
    model_args = {
        'threed': 'False',
        'num_tokens': 50,
        'dim_model': 128,
        'num_classes': 20,
        'num_heads': 16,
        'classif': False,
        'num_encoder_layers': 8,
        'num_decoder_layers': 3,
        'dropout_p': 0.1,
        'device': str(device),
        'embedding': True,
        'step': 30
    }

    model = transmodelposetoemg.TransformerEnc(**model_args)

    print(f'Loading weights from: {model_path}')
    checkpoint = torch.load(model_path, map_location='cpu', weights_only=False)
    state_dict = checkpoint['my_model']

    # 3D→2D 가중치 변환
    if 'conv1.weight' in state_dict and state_dict['conv1.weight'].shape[2] == 75:
        print('Converting 3D weights to 2D...')
        old_w = state_dict['conv1.weight']
        new_w = torch.zeros(126, 1, 50, 9)
        for j in range(25):
            new_w[:, :, j*2, :] = old_w[:, :, j*3, :]
            new_w[:, :, j*2+1, :] = old_w[:, :, j*3+1, :]
        state_dict['conv1.weight'] = new_w

    model.load_state_dict(state_dict, strict=False)
    model.to(device)
    model.eval()

    start_epoch = checkpoint.get('epoch', 0)
    return model, start_epoch


def main():
    parser = argparse.ArgumentParser(description='2D Pose to EMG Inference')
    parser.add_argument('--name', type=str, default='test_2d_posetoemg')
    parser.add_argument('--resume', type=str, required=True)
    parser.add_argument('--data_path_train', type=str,
                        default='musclesinaction/ablation/datasetsplits/train.txt')
    parser.add_argument('--data_path_val', type=str,
                        default='musclesinaction/ablation/datasetsplits/val.txt')
    parser.add_argument('--device', type=str, default='cuda')
    parser.add_argument('--num_workers', type=int, default=0)
    parser.add_argument('--seed', type=int, default=100)
    parser.add_argument('--cond', type=str, default='True')
    parser.add_argument('--std', type=str, default='False')
    args = parser.parse_args()

    # 시드 설정
    np.random.seed(args.seed)
    random.seed(args.seed)
    torch.manual_seed(args.seed)

    device = torch.device(args.device if torch.cuda.is_available() else 'cpu')
    print(f'Device: {device}')

    # 모델 로드
    model, _ = load_model_2d(args.resume, device)

    # 출력 디렉토리
    output_dir = os.path.join('checkpoints', args.name, 'results')
    os.makedirs(output_dir, exist_ok=True)
    print(f'Results will be saved to: {output_dir}')

    # 데이터 로더 생성 (2D MediaPipe용)
    print('Loading validation data...')

    # 간단한 args 객체 생성
    class DataArgs:
        pass
    data_args = DataArgs()
    data_args.data_path_train = args.data_path_train
    data_args.data_path_val = args.data_path_val
    data_args.bs = 1
    data_args.num_workers = args.num_workers
    data_args.percent = 1.0
    data_args.std = args.std
    data_args.step = 30
    data_args.cond = args.cond

    (_, _, val_loader, _, _) = data_mediapipe.create_train_val_data_loaders_2d(data_args, None)

    print(f'Validation samples: {len(val_loader.dataset)}')

    # 추론
    list_of_val_emg = []
    list_of_pred_emg = []
    list_of_skeleton_2d = []
    list_of_conditions = []

    print('Running inference...')
    start_time = time.time()

    for cur_step, data_retval in enumerate(tqdm.tqdm(val_loader)):
        twodskeleton = data_retval['2dskeleton']
        emggroundtruth = data_retval['emg_values'].to(device)
        cond = data_retval['condval'].to(device)

        # 2D 입력: (batch, 30, 25, 2) → (batch, 30, 50)
        skeleton = twodskeleton.reshape(twodskeleton.shape[0], twodskeleton.shape[1], -1).to(device)

        with torch.no_grad():
            emg_output = model(skeleton, cond)

        list_of_pred_emg.append(emg_output.detach().cpu().numpy())
        list_of_val_emg.append(emggroundtruth.cpu().numpy())
        list_of_skeleton_2d.append(twodskeleton.cpu().numpy())
        list_of_conditions.append(cond.cpu().numpy())

    elapsed = time.time() - start_time
    print(f'Inference done: {elapsed:.1f}s ({len(val_loader)} samples)')

    # 데이터 결합
    gtemg = np.concatenate(list_of_val_emg, axis=0)
    predemg = np.concatenate(list_of_pred_emg, axis=0)
    skeleton_2d = np.concatenate(list_of_skeleton_2d, axis=0)
    conditions = np.concatenate(list_of_conditions, axis=0)

    # RMSE 계산
    msel = torch.nn.MSELoss()
    rmse = torch.sqrt(msel(torch.tensor(gtemg.flatten()), torch.tensor(predemg.flatten())))
    print(f'\nRMSE: {rmse.item():.4f}')

    # 근육별 RMSE
    muscle_names = ['R.Quad', 'L.Quad', 'R.Ham', 'L.Ham',
                    'R.Glut', 'L.Glut', 'L.Bicep', 'R.Bicep']

    print('\nMuscle-wise RMSE:')
    print('-' * 30)
    muscle_rmse = []
    for i, name in enumerate(muscle_names):
        gt_ch = gtemg.reshape(-1, 8)[:, i] if gtemg.reshape(-1, 8).shape[1] >= 8 else gtemg.flatten()
        pred_ch = predemg.reshape(-1, 8)[:, i] if predemg.reshape(-1, 8).shape[1] >= 8 else predemg.flatten()
        ch_rmse = np.sqrt(np.mean((gt_ch - pred_ch) ** 2))
        muscle_rmse.append(ch_rmse)
        print(f'  {name:>8}: {ch_rmse:.4f}')

    # 데이터 저장
    print(f'\nSaving results to {output_dir}...')
    np.save(os.path.join(output_dir, 'predicted_emg.npy'), predemg)
    np.save(os.path.join(output_dir, 'groundtruth_emg.npy'), gtemg)
    np.save(os.path.join(output_dir, 'skeleton_2d.npy'), skeleton_2d)
    np.save(os.path.join(output_dir, 'conditions.npy'), conditions)

    with open(os.path.join(output_dir, 'results_summary.txt'), 'w') as f:
        f.write(f'Mode: 2D MediaPipe\n')
        f.write(f'RMSE: {rmse.item():.4f}\n')
        f.write(f'Predicted EMG shape: {predemg.shape}\n')
        f.write(f'Ground Truth EMG shape: {gtemg.shape}\n')
        f.write(f'Inference time: {elapsed:.1f}s\n')
        f.write(f'\nMuscle-wise RMSE:\n')
        for name, r in zip(muscle_names, muscle_rmse):
            f.write(f'  {name}: {r:.4f}\n')

    # 시각화
    num_samples = min(500, len(gtemg.flatten()) // 8)
    fig, axes = plt.subplots(4, 2, figsize=(16, 12))
    fig.suptitle(f'2D Pose to EMG - RMSE: {rmse.item():.4f}', fontsize=14)

    for i, (ax, name) in enumerate(zip(axes.flatten(), muscle_names)):
        gt_ch = gtemg[:num_samples, :, i].flatten() if len(gtemg.shape) > 2 else gtemg.reshape(-1, 8)[:num_samples, i]
        pred_ch = predemg[:num_samples, :, i].flatten() if len(predemg.shape) > 2 else predemg.reshape(-1, 8)[:num_samples, i]

        ax.plot(gt_ch, label='Ground Truth', alpha=0.7, linewidth=1)
        ax.plot(pred_ch, label='Predicted', alpha=0.7, linewidth=1)
        ax.set_title(f'{name} (RMSE: {muscle_rmse[i]:.2f})')
        ax.set_xlabel('Time')
        ax.set_ylabel('EMG Value')
        ax.legend(loc='upper right')
        ax.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, 'emg_comparison_2d.png'), dpi=150)
    plt.close()

    # 근육별 RMSE 막대 그래프
    fig, ax = plt.subplots(figsize=(10, 6))
    bars = ax.bar(muscle_names, muscle_rmse, color='steelblue', edgecolor='black')
    ax.set_title(f'RMSE by Muscle (2D Mode, Total RMSE: {rmse.item():.4f})')
    ax.set_xlabel('Muscle')
    ax.set_ylabel('RMSE')
    ax.set_xticklabels(muscle_names, rotation=45, ha='right')
    for bar, val in zip(bars, muscle_rmse):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.1,
                f'{val:.2f}', ha='center', va='bottom', fontsize=9)
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, 'rmse_by_muscle_2d.png'), dpi=150)
    plt.close()

    print(f'\nAll results saved to: {output_dir}')
    print(f'  - predicted_emg.npy')
    print(f'  - groundtruth_emg.npy')
    print(f'  - results_summary.txt')
    print(f'  - emg_comparison_2d.png')
    print(f'  - rmse_by_muscle_2d.png')


if __name__ == '__main__':
    main()
