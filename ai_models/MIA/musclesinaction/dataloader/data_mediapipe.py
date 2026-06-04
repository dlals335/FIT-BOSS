"""
MediaPipe 2D 기반 데이터 로딩 모듈
기존 VIBE/SMPL 3D 데이터를 2D로 변환하거나, 새로운 MediaPipe 데이터를 로드
"""

import numpy as np
import random
import torch
import os

torch.backends.cudnn.deterministic = True
random.seed(1)
torch.manual_seed(1)
torch.cuda.manual_seed(1)
np.random.seed(1)


def _seed_worker(worker_id):
    worker_seed = torch.initial_seed() % (2 ** 32)
    np.random.seed(worker_seed)
    random.seed(worker_seed)


def create_train_val_data_loaders_2d(args, logger):
    """
    2D MediaPipe 기반 데이터 로더 생성
    """
    dset_args = dict()
    dset_args['percent'] = args.percent
    dset_args['std'] = args.std
    dset_args['step'] = int(args.step)
    dset_args['cond'] = args.cond

    train_dataset = MediaPipeDataset(
        args.data_path_train, logger, 'train', **dset_args)

    val_aug_dataset = MediaPipeDataset(
        args.data_path_val, logger, 'val', **dset_args)

    train_loader = torch.utils.data.DataLoader(
        train_dataset, batch_size=args.bs, num_workers=int(args.num_workers),
        shuffle=True, worker_init_fn=_seed_worker, drop_last=True, pin_memory=False)

    val_aug_loader = torch.utils.data.DataLoader(
        val_aug_dataset, batch_size=args.bs, num_workers=int(args.num_workers),
        shuffle=True, worker_init_fn=_seed_worker, drop_last=True, pin_memory=False)

    return (train_loader, train_loader, val_aug_loader, val_aug_loader, dset_args)


class MediaPipeDataset(torch.utils.data.Dataset):
    """
    MediaPipe 2D 관절 좌표 기반 데이터셋

    기존 MIA 데이터(joints3d)를 2D로 변환하여 사용하거나,
    새로운 MediaPipe 데이터(joints2d_mediapipe.npy)를 직접 로드
    """

    def __init__(self, dataset_root, logger, phase, percent, step, std, cond, transform=None):
        self.phase = phase

        with open(dataset_root) as f:
            lines = f.readlines()
            self.all_files = lines
            file_count = len(self.all_files)
            print('File count:', file_count)
            self.dset_size = file_count
            self.file_count = file_count

        self.std = std
        self.dataset_root = dataset_root
        self.logger = logger
        self.phase = phase
        self.cond = cond
        self.transform = transform
        self.percent = float(percent)
        self.step = int(step)
        self.maxemg = 100

        self.muscles = ['rightquad', 'leftquad', 'rightham', 'leftham',
                        'rightglutt', 'leftglutt', 'leftbicep', 'rightbicep']

    def __len__(self):
        return int((self.dset_size) * self.percent)

    def __getitem__(self, index):
        filepath = self.all_files[index].split("\n")[0]

        # EMG 데이터 로드
        if self.std == "True":
            emg_values = np.load(filepath + "/emgvaluesstd.npy")
        else:
            emg_values = np.load(filepath + "/emgvalues.npy")

        # 2D 관절 데이터 로드
        # 우선순위: joints2d_mediapipe.npy > joints2d.npy (xy만 사용) > joints3d.npy (xy만 사용)
        if os.path.exists(filepath + "/joints2d_mediapipe.npy"):
            # 새로운 MediaPipe 데이터
            twod_joints = np.load(filepath + "/joints2d_mediapipe.npy")
        elif os.path.exists(filepath + "/joints2d.npy"):
            # 기존 2D 데이터
            twod_joints = np.load(filepath + "/joints2d.npy")
        else:
            # 3D 데이터에서 xy만 추출
            threed_joints = np.load(filepath + "/joints3d.npy")
            twod_joints = threed_joints[:, :, :2]  # z 제거

        # 25개 관절만 사용
        twod_joints = twod_joints[:, :25, :]

        # 정규화 (선택적)
        twod_joints = self._normalize_joints(twod_joints)

        person = filepath.split("/")[2]

        # 피험자별 EMG min/max (기존과 동일)
        themax, themin = self._get_emg_range(person)

        # 피험자 조건값 (기존과 동일)
        condval, condvalbad = self._get_condition(person)

        result = {
            'condval': condval,
            'condvalbad': condvalbad,
            'max': themax,
            'min': themin,
            'emg_values': emg_values.transpose(1, 0),
            '2dskeleton': twod_joints[:, :25, :],
            'filepath': filepath,
            'indexpath': filepath.split("/")[-1]
        }

        return result

    def _normalize_joints(self, joints):
        """
        관절 좌표 정규화

        Args:
            joints: (frames, 25, 2) 형태의 관절 좌표

        Returns:
            정규화된 관절 좌표
        """
        joints = joints.copy().astype(np.float32)

        for i in range(len(joints)):
            # 중심 이동 (pelvis 기준)
            center = joints[i, 0, :]  # pelvis
            joints[i] = joints[i] - center

            # 스케일 정규화
            max_dist = np.max(np.abs(joints[i]))
            if max_dist > 0:
                joints[i] = joints[i] / max_dist

        return joints

    def _get_emg_range(self, person):
        """피험자별 EMG 범위 반환"""
        emg_ranges = {
            'Subject0': ([226.0, 159.0, 283.0, 233.0, 406.0, 139.0, 276.0, 235.0],
                         [7.0, 8.0, 9.0, 2.0, 9.0, 10.0, 8.0, 2.0]),
            'Subject1': ([355.0, 231.0, 242.0, 128.0, 473.0, 183.0, 197.0, 98.0],
                         [3.0, 2.0, 2.0, 2.0, 2.0, 3.0, 2.0, 2.0]),
            'Subject2': ([119.0, 178.0, 83.0, 102.0, 176.0, 106.0, 95.0, 75.0],
                         [2.0, 2.0, 2.0, 1.0, 4.0, 3.0, 2.0, 1.0]),
            'Subject3': ([207.0, 97.0, 154.0, 112.0, 182.0, 122.0, 176.0, 123.0],
                         [2.0, 3.0, 2.0, 1.0, 3.0, 3.0, 3.0, 2.0]),
            'Subject4': ([177.0, 125.0, 85.0, 167.0, 176.0, 110.0, 130.0, 199.0],
                         [2.0, 3.0, 0.0, 1.0, 1.0, 2.0, 2.0, 3.0]),
            'Subject5': ([213.0, 115.0, 192.0, 128.0, 207.0, 147.0, 218.0, 114.0],
                         [2.0, 1.0, 2.0, 1.0, 2.0, 2.0, 4.0, 1.0]),
            'Subject6': ([289.0, 141.0, 116.0, 179.0, 452.0, 174.0, 135.0, 177.0],
                         [1.0, 3.0, 2.0, 7.0, 2.0, 1.0, 3.0, 4.0]),
            'Subject7': ([177.0, 120.0, 175.0, 146.0, 147.0, 94.0, 243.0, 209.0],
                         [3.0, 2.0, 2.0, 6.0, 2.0, 0.0, 2.0, 6.0]),
            'Subject8': ([154.0, 53.0, 74.0, 102.0, 183.0, 59.0, 152.0, 135.0],
                         [2.0, 3.0, 2.0, 2.0, 3.0, 1.0, 2.0, 2.0]),
        }

        if person in emg_ranges:
            themax, themin = emg_ranges[person]
        else:
            themax = [174.0, 134.0, 125.0, 151.0, 170.0, 161.0, 119.0, 137.0]
            themin = [3.0, 14.0, 4.0, 3.0, 7.0, 5.0, 8.0, 5.0]

        return np.array(themax), np.array(themin)

    def _get_condition(self, person):
        """피험자별 조건값 반환"""
        if self.cond != 'True':
            return np.array([0.1]), np.array([0.9])

        cond_values = {
            'Subject0': (1.0, 0.1),
            'Subject1': (0.9, 0.3),
            'Subject2': (0.8, 0.6),
            'Subject3': (0.7, 0.6),
            'Subject4': (0.6, 0.1),
            'Subject5': (0.5, 0.6),
            'Subject6': (0.4, 0.6),
            'Subject7': (0.3, 0.6),
            'Subject8': (0.2, 0.6),
        }

        if person in cond_values:
            condval, condvalbad = cond_values[person]
        else:
            condval, condvalbad = 0.1, 0.9

        return np.array([condval]), np.array([condvalbad])
