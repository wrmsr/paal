.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $4096, %rsp
	pushq %rbx
	pushq %r12
	movl $4096, %edx
	xorl %esi, %esi
	leaq -4096(%rbp), %rdi
	callq memset
	movq -4096(%rbp), %rax
	addq $13, %rax
	movq %rax, -4096(%rbp)
	leaq -4096(%rbp), %rax
.p2align 4
.Lbb1:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb3
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $2, %rcx
	movq %rcx, 8(%rax)
	movq 32(%rax), %rcx
	addq $5, %rcx
	movq %rcx, 32(%rax)
	movq 40(%rax), %rcx
	addq $2, %rcx
	movq %rcx, 40(%rax)
	movq 48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 48(%rax)
	jmp .Lbb1
.Lbb3:
	movq %rax, %rcx
	movq 40(%rcx), %rax
	addq $6, %rax
	movq %rax, 40(%rcx)
	movq 48(%rcx), %rax
	addq $-3, %rax
	movq %rax, 48(%rcx)
	leaq 128(%rcx), %rax
	movq 128(%rcx), %rdx
	addq $15, %rdx
	movq %rdx, 128(%rcx)
.p2align 4
.Lbb4:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb11
.p2align 4
.Lbb5:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb7
	addq $72, %rax
	jmp .Lbb5
.Lbb7:
	addq $1, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb8:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb10
	addq $-72, %rax
	jmp .Lbb8
.Lbb10:
	movq %rax, %rcx
	addq $72, %rax
	movq 72(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 72(%rcx)
	jmp .Lbb4
.Lbb11:
	addq $1, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb12:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb16
.p2align 4
.Lbb13:
	movq 64(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb15
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	jmp .Lbb13
.Lbb15:
	addq $72, %rax
	jmp .Lbb12
.Lbb16:
	addq $-72, %rax
.p2align 4
.Lbb17:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1866
.p2align 4
.Lbb18:
	movq 64(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb20
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	jmp .Lbb18
.Lbb20:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, 64(%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $5, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb21:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb26
	addq $-1, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb23:
	movq (%rax), %rcx
	leaq 72(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb25
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb23
.Lbb25:
	movq %rdx, %rax
	jmp .Lbb21
.Lbb26:
	movq 56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 56(%rax)
	movq 272(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 272(%rax)
	leaq 136(%rax), %rcx
.p2align 4
.Lbb27:
	movq (%rcx), %rax
	testl %eax, %eax
	jz .Lbb29
	addq $-72, %rcx
	jmp .Lbb27
.Lbb29:
	leaq 24(%rcx), %rax
.p2align 4
.Lbb30:
	movq 24(%rcx), %rdx
	testl %edx, %edx
	jz .Lbb32
	addq $-1, %rdx
	movq %rdx, 24(%rcx)
	jmp .Lbb30
.Lbb32:
	addq $1, %rdx
	movq %rdx, 24(%rcx)
.p2align 4
.Lbb33:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1865
	addq $48, %rax
.p2align 4
.Lbb35:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb39
.p2align 4
.Lbb36:
	movq 56(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb38
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	jmp .Lbb36
.Lbb38:
	addq $72, %rax
	jmp .Lbb35
.Lbb39:
	addq $-72, %rax
.p2align 4
.Lbb40:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1864
.p2align 4
.Lbb41:
	movq 56(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb43
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	jmp .Lbb41
.Lbb43:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, 56(%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $4, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb44:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb49
	addq $-1, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb46:
	movq (%rax), %rcx
	leaq 72(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb48
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb46
.Lbb48:
	movq %rdx, %rax
	jmp .Lbb44
.Lbb49:
	movq 48(%rax), %rdx
	addq $1, %rdx
	movq %rdx, 48(%rax)
	addq $7, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb50:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb55
	addq $-1, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb52:
	movq (%rax), %rcx
	leaq 72(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb54
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb52
.Lbb54:
	movq %rdx, %rax
	jmp .Lbb50
.Lbb55:
	movq 48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 48(%rax)
	subq $80, %rax
.p2align 4
.Lbb56:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb58
	addq $-72, %rax
	jmp .Lbb56
.Lbb58:
	leaq 24(%rax), %rcx
.p2align 4
.Lbb59:
	movq (%rcx), %rax
	leaq 48(%rcx), %rbx
	testl %eax, %eax
	jz .Lbb1677
.p2align 4
.Lbb60:
	testl %eax, %eax
	jnz .Lbb1676
.p2align 4
.Lbb61:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb69
	leaq 56(%rbx), %rax
.p2align 4
.Lbb63:
	movq (%rax), %rcx
	leaq -48(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb65
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -48(%rax)
	jmp .Lbb63
.Lbb65:
	movq %rdx, %rax
.p2align 4
.Lbb66:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb68
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 48(%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb66
.Lbb68:
	leaq 64(%rax), %rbx
	jmp .Lbb61
.Lbb69:
	leaq -72(%rbx), %rax
.p2align 4
.Lbb70:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb72
	addq $-72, %rax
	jmp .Lbb70
.Lbb72:
	addq $72, %rax
.p2align 4
.Lbb73:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb81
	addq $64, %rax
.p2align 4
.Lbb75:
	movq (%rax), %rcx
	leaq -56(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb77
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	jmp .Lbb75
.Lbb77:
	movq %rdx, %rax
.p2align 4
.Lbb78:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb80
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 56(%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb78
.Lbb80:
	addq $64, %rax
	jmp .Lbb73
.Lbb81:
	addq $-72, %rax
.p2align 4
.Lbb82:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb84
	subq $72, %rax
	jmp .Lbb82
.Lbb84:
	addq $56, %rax
.p2align 4
.Lbb85:
	movq (%rax), %rcx
	leaq -56(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb87
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	jmp .Lbb85
.Lbb87:
	movq %rdx, %rax
.p2align 4
.Lbb88:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb90
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 56(%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	jmp .Lbb88
.Lbb90:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	addq $15, %rdx
	movq %rdx, 72(%rcx)
.p2align 4
.Lbb91:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb115
.p2align 4
.Lbb92:
	movq (%rax), %rdx
	movq %rax, %rcx
	addq $72, %rax
	testl %edx, %edx
	jnz .Lbb92
	movq %rcx, %rax
	leaq 1(%rdx), %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb94:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb114
.p2align 4
.Lbb95:
	movq 16(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb113
.p2align 4
.Lbb96:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb112
.p2align 4
.Lbb97:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb111
.p2align 4
.Lbb98:
	movq 40(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb110
.p2align 4
.Lbb99:
	movq 48(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb109
.p2align 4
.Lbb100:
	movq 56(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb108
.p2align 4
.Lbb101:
	movq 64(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb107
.p2align 4
.Lbb102:
	movq 72(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb106
.p2align 4
.Lbb103:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb105
	addq $-72, %rax
	jmp .Lbb103
.Lbb105:
	movq %rax, %rcx
	addq $72, %rax
	movq 72(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 72(%rcx)
	jmp .Lbb91
.Lbb106:
	addq $-1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb102
.Lbb107:
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	jmp .Lbb101
.Lbb108:
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	jmp .Lbb100
.Lbb109:
	addq $-1, %rcx
	movq %rcx, 48(%rax)
	jmp .Lbb99
.Lbb110:
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp .Lbb98
.Lbb111:
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb97
.Lbb112:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb96
.Lbb113:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb95
.Lbb114:
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb94
.Lbb115:
	addq $1, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb116:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb118
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $72, %rax
	jmp .Lbb116
.Lbb118:
	addq $-72, %rax
.p2align 4
.Lbb119:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb121
	addq $-72, %rax
	jmp .Lbb119
.Lbb121:
	addq $72, %rax
.p2align 4
.Lbb122:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb151
	movq 8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	addq $40, %rax
.p2align 4
.Lbb124:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb126
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp .Lbb124
.Lbb126:
	movq %rdx, %rax
.p2align 4
.Lbb127:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb140
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	subq $8, %rax
.p2align 4
.Lbb129:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb137
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $16, %rax
.p2align 4
.Lbb131:
	movq (%rax), %rcx
	leaq -16(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb133
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	jmp .Lbb131
.Lbb133:
	movq %rdx, %rax
.p2align 4
.Lbb134:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb136
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb134
.Lbb136:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $72, %rax
	jmp .Lbb129
.Lbb137:
	addq $-64, %rax
.p2align 4
.Lbb138:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb127
	addq $-72, %rax
	jmp .Lbb138
.Lbb140:
	addq $72, %rax
.p2align 4
.Lbb141:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb143
	addq $72, %rax
	jmp .Lbb141
.Lbb143:
	subq $72, %rax
.p2align 4
.Lbb144:
	movq (%rax), %rcx
	addq $8, %rax
	testl %ecx, %ecx
	jz .Lbb148
.p2align 4
.Lbb145:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb147
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb145
.Lbb147:
	addq $-80, %rax
	jmp .Lbb144
.p2align 4
.Lbb148:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb150
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb148
.Lbb150:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	addq $56, %rax
	jmp .Lbb122
.Lbb151:
	addq $-72, %rax
.p2align 4
.Lbb152:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb168
.p2align 4
.Lbb153:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz .Lbb155
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp .Lbb153
.Lbb155:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $32, %rax
.p2align 4
.Lbb156:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb164
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	subq $24, %rax
.p2align 4
.Lbb158:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb160
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -48(%rax)
	jmp .Lbb158
.Lbb160:
	movq %rdx, %rax
.p2align 4
.Lbb161:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb163
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb161
.Lbb163:
	addq $32, %rax
	jmp .Lbb156
.Lbb164:
	addq $-24, %rax
.p2align 4
.Lbb165:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb167
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb165
.Lbb167:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	subq $80, %rax
	jmp .Lbb152
.Lbb168:
	addq $72, %rax
.p2align 4
.Lbb169:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb171
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $72, %rax
	jmp .Lbb169
.Lbb171:
	addq $-72, %rax
.p2align 4
.Lbb172:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb174
	addq $-72, %rax
	jmp .Lbb172
.Lbb174:
	addq $72, %rax
.p2align 4
.Lbb175:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb204
	movq 8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	addq $48, %rax
.p2align 4
.Lbb177:
	movq (%rax), %rcx
	leaq -40(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb179
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -40(%rax)
	jmp .Lbb177
.Lbb179:
	movq %rdx, %rax
.p2align 4
.Lbb180:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb193
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	subq $8, %rax
.p2align 4
.Lbb182:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb190
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $24, %rax
.p2align 4
.Lbb184:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb186
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp .Lbb184
.Lbb186:
	movq %rdx, %rax
.p2align 4
.Lbb187:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb189
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb187
.Lbb189:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $72, %rax
	jmp .Lbb182
.Lbb190:
	addq $-64, %rax
.p2align 4
.Lbb191:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb180
	addq $-72, %rax
	jmp .Lbb191
.Lbb193:
	addq $72, %rax
.p2align 4
.Lbb194:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb196
	addq $72, %rax
	jmp .Lbb194
.Lbb196:
	addq $-72, %rax
.p2align 4
.Lbb197:
	movq (%rax), %rcx
	addq $16, %rax
	testl %ecx, %ecx
	jz .Lbb201
.p2align 4
.Lbb198:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb200
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb198
.Lbb200:
	addq $-88, %rax
	jmp .Lbb197
.p2align 4
.Lbb201:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb203
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb201
.Lbb203:
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	addq $48, %rax
	jmp .Lbb175
.Lbb204:
	addq $-72, %rax
.p2align 4
.Lbb205:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb221
.p2align 4
.Lbb206:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz .Lbb208
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp .Lbb206
.Lbb208:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $32, %rax
.p2align 4
.Lbb209:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb217
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	subq $24, %rax
.p2align 4
.Lbb211:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb213
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -48(%rax)
	jmp .Lbb211
.Lbb213:
	movq %rdx, %rax
.p2align 4
.Lbb214:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb216
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb214
.Lbb216:
	addq $32, %rax
	jmp .Lbb209
.Lbb217:
	addq $-24, %rax
.p2align 4
.Lbb218:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb220
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb218
.Lbb220:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	subq $80, %rax
	jmp .Lbb205
.Lbb221:
	addq $72, %rax
.p2align 4
.Lbb222:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb227
	addq $32, %rax
.p2align 4
.Lbb224:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb226
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -288(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -288(%rax)
	jmp .Lbb224
.Lbb226:
	addq $40, %rax
	jmp .Lbb222
.Lbb227:
	addq $-72, %rax
.p2align 4
.Lbb228:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb230
	addq $-72, %rax
	jmp .Lbb228
.Lbb230:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	addq $15, %rdx
	movq %rdx, 72(%rcx)
.p2align 4
.Lbb231:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb238
.p2align 4
.Lbb232:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb234
	addq $72, %rax
	jmp .Lbb232
.Lbb234:
	movq -72(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -72(%rax)
	subq $144, %rax
.p2align 4
.Lbb235:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb237
	addq $-72, %rax
	jmp .Lbb235
.Lbb237:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 72(%rcx)
	jmp .Lbb231
.Lbb238:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq 168(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 168(%rax)
	addq $144, %rax
.p2align 4
.Lbb239:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb241
	subq $72, %rax
	jmp .Lbb239
.Lbb241:
	addq $72, %rax
.p2align 4
.Lbb242:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb291
	addq $24, %rax
.p2align 4
.Lbb244:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb246
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -24(%rax)
	jmp .Lbb244
.Lbb246:
	xchgq %rdx, %rcx
	addq $1, %rdx
	movq %rdx, (%rax)
.p2align 4
.Lbb247:
	movq (%rcx), %rdx
	leaq 32(%rcx), %rax
	testl %edx, %edx
	jz .Lbb263
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 24(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 24(%rcx)
.p2align 4
.Lbb249:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb251
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp .Lbb249
.Lbb251:
	movq %rdx, %rax
.p2align 4
.Lbb252:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb262
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	subq $72, %rax
.p2align 4
.Lbb254:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb261
.p2align 4
.Lbb255:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb257
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb255
.Lbb257:
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
.p2align 4
.Lbb258:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb260
	addq $72, %rax
	jmp .Lbb258
.Lbb260:
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb252
.Lbb261:
	subq $72, %rax
	jmp .Lbb254
.Lbb262:
	movq %rax, %rcx
	jmp .Lbb247
.Lbb263:
	addq $1, %rdx
	movq %rdx, (%rcx)
.p2align 4
.Lbb264:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb266
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -32(%rax)
	jmp .Lbb264
.Lbb266:
	xchgq %rax, %rcx
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
.p2align 4
.Lbb267:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb284
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	addq $24, %rax
.p2align 4
.Lbb269:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb271
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp .Lbb269
.Lbb271:
	movq %rdx, %rax
.p2align 4
.Lbb272:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb267
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	subq $72, %rax
.p2align 4
.Lbb274:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb283
.p2align 4
.Lbb275:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb277
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb275
.Lbb277:
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
.p2align 4
.Lbb278:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb282
.p2align 4
.Lbb279:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb281
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb279
.Lbb281:
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb272
.Lbb282:
	addq $72, %rax
	jmp .Lbb278
.Lbb283:
	addq $-72, %rax
	jmp .Lbb274
.Lbb284:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $8, %rax
.p2align 4
.Lbb285:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb290
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-8, %rax
.p2align 4
.Lbb287:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb289
	addq $72, %rax
	jmp .Lbb287
.Lbb289:
	subq $64, %rax
	jmp .Lbb285
.Lbb290:
	addq $64, %rax
	jmp .Lbb242
.Lbb291:
	addq $-72, %rax
.p2align 4
.Lbb292:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb294
	addq $-72, %rax
	jmp .Lbb292
.Lbb294:
	addq $-56, %rax
.p2align 4
.Lbb295:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb297
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	movq 32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb295
.Lbb297:
	movq 72(%rax), %rcx
	leaq 19(%rcx), %rdx
	movq %rdx, 72(%rax)
	addq $26, %rcx
	movq %rcx, 72(%rax)
	addq $88, %rax
.p2align 4
.Lbb298:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb300
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp .Lbb298
.Lbb300:
	movq %rdx, %rax
.p2align 4
.Lbb301:
	movq (%rax), %rcx
	leaq 16(%rax), %rdx
	testl %ecx, %ecx
	jnz .Lbb1673
.p2align 4
.Lbb302:
	movq (%rdx), %rax
	testl %eax, %eax
	jz .Lbb1447
	movq -56(%rdx), %rax
	addq $1, %rax
	movq %rax, -56(%rdx)
	leaq -64(%rdx), %rax
.p2align 4
.Lbb304:
	movq (%rax), %rdx
	leaq 8(%rax), %rcx
	testl %edx, %edx
	jz .Lbb309
	addq $-1, %rdx
	movq %rdx, (%rax)
	movq -8(%rax), %rdx
	addq $1, %rdx
	movq %rdx, -8(%rax)
	movq 24(%rax), %rdx
	addq $1, %rdx
	movq %rdx, 24(%rax)
.p2align 4
.Lbb306:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz .Lbb308
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp .Lbb306
.Lbb308:
	movq %rcx, %rax
	jmp .Lbb304
.Lbb309:
	movq %rcx, %rax
.p2align 4
.Lbb310:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb315
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-16, %rax
.p2align 4
.Lbb312:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb314
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	movq 32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb312
.Lbb314:
	addq $24, %rax
	jmp .Lbb310
.Lbb315:
	addq $104, %rax
.p2align 4
.Lbb316:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb324
.p2align 4
.Lbb317:
	movq 16(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb323
.p2align 4
.Lbb318:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb322
.p2align 4
.Lbb319:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb321
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb319
.Lbb321:
	addq $72, %rax
	jmp .Lbb316
.Lbb322:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb318
.Lbb323:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb317
.Lbb324:
	addq $-72, %rax
.p2align 4
.Lbb325:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1446
.p2align 4
.Lbb326:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb328
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb326
.Lbb328:
	addq $72, %rax
.p2align 4
.Lbb329:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb337
	addq $40, %rax
.p2align 4
.Lbb331:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb333
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp .Lbb331
.Lbb333:
	movq %rdx, %rax
.p2align 4
.Lbb334:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb336
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb334
.Lbb336:
	addq $64, %rax
	jmp .Lbb329
.Lbb337:
	addq $-72, %rax
.p2align 4
.Lbb338:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb340
	addq $-72, %rax
	jmp .Lbb338
.Lbb340:
	addq $72, %rax
.p2align 4
.Lbb341:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb346
	addq $16, %rax
.p2align 4
.Lbb343:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb345
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq -72(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb343
.Lbb345:
	addq $56, %rax
	jmp .Lbb341
.Lbb346:
	addq $-72, %rax
.p2align 4
.Lbb347:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb349
	addq $-72, %rax
	jmp .Lbb347
.Lbb349:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	addq $15, %rdx
	movq %rdx, 72(%rcx)
.p2align 4
.Lbb350:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb374
.p2align 4
.Lbb351:
	movq (%rax), %rdx
	movq %rax, %rcx
	addq $72, %rax
	testl %edx, %edx
	jnz .Lbb351
	movq %rcx, %rax
	leaq 1(%rdx), %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb353:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb373
.p2align 4
.Lbb354:
	movq 16(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb372
.p2align 4
.Lbb355:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb371
.p2align 4
.Lbb356:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb370
.p2align 4
.Lbb357:
	movq 40(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb369
.p2align 4
.Lbb358:
	movq 48(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb368
.p2align 4
.Lbb359:
	movq 56(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb367
.p2align 4
.Lbb360:
	movq 64(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb366
.p2align 4
.Lbb361:
	movq 72(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb365
.p2align 4
.Lbb362:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb364
	addq $-72, %rax
	jmp .Lbb362
.Lbb364:
	movq %rax, %rcx
	addq $72, %rax
	movq 72(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 72(%rcx)
	jmp .Lbb350
.Lbb365:
	addq $-1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb361
.Lbb366:
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	jmp .Lbb360
.Lbb367:
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	jmp .Lbb359
.Lbb368:
	addq $-1, %rcx
	movq %rcx, 48(%rax)
	jmp .Lbb358
.Lbb369:
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp .Lbb357
.Lbb370:
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb356
.Lbb371:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb355
.Lbb372:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb354
.Lbb373:
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb353
.Lbb374:
	addq $1, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb375:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb377
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $72, %rax
	jmp .Lbb375
.Lbb377:
	subq $72, %rax
.p2align 4
.Lbb378:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb380
	addq $-72, %rax
	jmp .Lbb378
.Lbb380:
	addq $72, %rax
.p2align 4
.Lbb381:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb410
	movq 8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	addq $48, %rax
.p2align 4
.Lbb383:
	movq (%rax), %rcx
	leaq -40(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb385
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -40(%rax)
	jmp .Lbb383
.Lbb385:
	movq %rdx, %rax
.p2align 4
.Lbb386:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb399
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	subq $8, %rax
.p2align 4
.Lbb388:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb396
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $16, %rax
.p2align 4
.Lbb390:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb392
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	jmp .Lbb390
.Lbb392:
	subq $16, %rax
.p2align 4
.Lbb393:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb395
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb393
.Lbb395:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $72, %rax
	jmp .Lbb388
.Lbb396:
	addq $-64, %rax
.p2align 4
.Lbb397:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb386
	addq $-72, %rax
	jmp .Lbb397
.Lbb399:
	addq $72, %rax
.p2align 4
.Lbb400:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb402
	addq $72, %rax
	jmp .Lbb400
.Lbb402:
	addq $-72, %rax
.p2align 4
.Lbb403:
	movq (%rax), %rcx
	addq $8, %rax
	testl %ecx, %ecx
	jz .Lbb407
.p2align 4
.Lbb404:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb406
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb404
.Lbb406:
	addq $-80, %rax
	jmp .Lbb403
.p2align 4
.Lbb407:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb409
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb407
.Lbb409:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	addq $56, %rax
	jmp .Lbb381
.Lbb410:
	addq $-72, %rax
.p2align 4
.Lbb411:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb427
.p2align 4
.Lbb412:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz .Lbb414
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp .Lbb412
.Lbb414:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $24, %rax
.p2align 4
.Lbb415:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb423
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	subq $16, %rax
.p2align 4
.Lbb417:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb419
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	jmp .Lbb417
.Lbb419:
	movq %rdx, %rax
.p2align 4
.Lbb420:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb422
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb420
.Lbb422:
	addq $24, %rax
	jmp .Lbb415
.Lbb423:
	addq $-16, %rax
.p2align 4
.Lbb424:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb426
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb424
.Lbb426:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	subq $80, %rax
	jmp .Lbb411
.Lbb427:
	addq $72, %rax
.p2align 4
.Lbb428:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb436
	addq $48, %rax
.p2align 4
.Lbb430:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb432
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq -40(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb430
.Lbb432:
	addq $-40, %rax
.p2align 4
.Lbb433:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb435
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb433
.Lbb435:
	addq $64, %rax
	jmp .Lbb428
.Lbb436:
	addq $-72, %rax
.p2align 4
.Lbb437:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb439
	addq $-72, %rax
	jmp .Lbb437
.Lbb439:
	addq $72, %rax
.p2align 4
.Lbb440:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb442
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $72, %rax
	jmp .Lbb440
.Lbb442:
	addq $-72, %rax
.p2align 4
.Lbb443:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb445
	addq $-72, %rax
	jmp .Lbb443
.Lbb445:
	addq $72, %rax
.p2align 4
.Lbb446:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb475
	movq 8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	addq $48, %rax
.p2align 4
.Lbb448:
	movq (%rax), %rcx
	leaq -40(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb450
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -40(%rax)
	jmp .Lbb448
.Lbb450:
	movq %rdx, %rax
.p2align 4
.Lbb451:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb464
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	subq $8, %rax
.p2align 4
.Lbb453:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb461
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $16, %rax
.p2align 4
.Lbb455:
	movq (%rax), %rcx
	leaq -16(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb457
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	jmp .Lbb455
.Lbb457:
	movq %rdx, %rax
.p2align 4
.Lbb458:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb460
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb458
.Lbb460:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $72, %rax
	jmp .Lbb453
.Lbb461:
	addq $-64, %rax
.p2align 4
.Lbb462:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb451
	addq $-72, %rax
	jmp .Lbb462
.Lbb464:
	addq $72, %rax
.p2align 4
.Lbb465:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb467
	addq $72, %rax
	jmp .Lbb465
.Lbb467:
	addq $-72, %rax
.p2align 4
.Lbb468:
	movq (%rax), %rcx
	addq $8, %rax
	testl %ecx, %ecx
	jz .Lbb472
.p2align 4
.Lbb469:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb471
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb469
.Lbb471:
	addq $-80, %rax
	jmp .Lbb468
.p2align 4
.Lbb472:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb474
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb472
.Lbb474:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	addq $56, %rax
	jmp .Lbb446
.Lbb475:
	addq $-72, %rax
.p2align 4
.Lbb476:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb492
.p2align 4
.Lbb477:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz .Lbb479
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp .Lbb477
.Lbb479:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $32, %rax
.p2align 4
.Lbb480:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb488
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	subq $24, %rax
.p2align 4
.Lbb482:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb484
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -48(%rax)
	jmp .Lbb482
.Lbb484:
	movq %rdx, %rax
.p2align 4
.Lbb485:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb487
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb485
.Lbb487:
	addq $32, %rax
	jmp .Lbb480
.Lbb488:
	addq $-24, %rax
.p2align 4
.Lbb489:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb491
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb489
.Lbb491:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	subq $80, %rax
	jmp .Lbb476
.Lbb492:
	addq $72, %rax
.p2align 4
.Lbb493:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb498
	addq $32, %rax
.p2align 4
.Lbb495:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb497
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -288(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -288(%rax)
	jmp .Lbb495
.Lbb497:
	addq $40, %rax
	jmp .Lbb493
.Lbb498:
	addq $-72, %rax
.p2align 4
.Lbb499:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb501
	addq $-72, %rax
	jmp .Lbb499
.Lbb501:
	addq $72, %rax
.p2align 4
.Lbb502:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb507
	addq $24, %rax
.p2align 4
.Lbb504:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb506
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -288(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -288(%rax)
	jmp .Lbb504
.Lbb506:
	addq $48, %rax
	jmp .Lbb502
.Lbb507:
	addq $-72, %rax
.p2align 4
.Lbb508:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb510
	addq $-72, %rax
	jmp .Lbb508
.Lbb510:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	leaq 8(%rdx), %rsi
	movq %rsi, 72(%rcx)
	addq $15, %rdx
	movq %rdx, 72(%rcx)
.p2align 4
.Lbb511:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb518
.p2align 4
.Lbb512:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb514
	addq $72, %rax
	jmp .Lbb512
.Lbb514:
	movq -72(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -72(%rax)
	subq $144, %rax
.p2align 4
.Lbb515:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb517
	addq $-72, %rax
	jmp .Lbb515
.Lbb517:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 72(%rcx)
	jmp .Lbb511
.Lbb518:
	addq $1, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb519:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb527
	addq $64, %rax
.p2align 4
.Lbb521:
	movq (%rax), %rcx
	leaq -56(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb523
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	jmp .Lbb521
.Lbb523:
	movq %rdx, %rax
.p2align 4
.Lbb524:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb526
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 56(%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb524
.Lbb526:
	addq $64, %rax
	jmp .Lbb519
.Lbb527:
	addq $-72, %rax
.p2align 4
.Lbb528:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb530
	addq $-72, %rax
	jmp .Lbb528
.Lbb530:
	addq $72, %rax
.p2align 4
.Lbb531:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb535
.p2align 4
.Lbb532:
	movq 48(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb534
	addq $-1, %rcx
	movq %rcx, 48(%rax)
	jmp .Lbb532
.Lbb534:
	addq $72, %rax
	jmp .Lbb531
.Lbb535:
	addq $-72, %rax
.p2align 4
.Lbb536:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb538
	addq $-72, %rax
	jmp .Lbb536
.Lbb538:
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $40, %rax
.p2align 4
.Lbb539:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb541
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -8(%rax)
	leaq -40(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb539
.Lbb541:
	addq $8, %rax
.p2align 4
.Lbb542:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb550
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-48, %rax
.p2align 4
.Lbb544:
	movq (%rax), %rcx
	leaq 40(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb546
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	movq 32(%rax), %rcx
	addq $2, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb544
.Lbb546:
	movq %rdx, %rax
.p2align 4
.Lbb547:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb549
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq -40(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb547
.Lbb549:
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $8, %rax
	jmp .Lbb542
.Lbb550:
	addq $-8, %rax
.p2align 4
.Lbb551:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb553
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb551
.Lbb553:
	addq $-40, %rax
.p2align 4
.Lbb554:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1445
.p2align 4
.Lbb555:
	movq 48(%rax), %rdx
	testl %edx, %edx
	jz .Lbb557
	addq $-1, %rdx
	movq %rdx, 48(%rax)
	jmp .Lbb555
.Lbb557:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $32, %rax
.p2align 4
.Lbb558:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb560
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -32(%rax)
	jmp .Lbb558
.Lbb560:
	xchgq %rax, %rcx
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
.p2align 4
.Lbb561:
	movq (%rax), %rcx
	leaq 32(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb690
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
.p2align 4
.Lbb563:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb612
	addq $16, %rax
.p2align 4
.Lbb565:
	movq (%rax), %rcx
	leaq -16(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb567
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -16(%rax)
	jmp .Lbb565
.Lbb567:
	xchgq %rdx, %rcx
	addq $1, %rdx
	movq %rdx, (%rax)
.p2align 4
.Lbb568:
	movq (%rcx), %rdx
	leaq 24(%rcx), %rax
	testl %edx, %edx
	jz .Lbb584
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 16(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 16(%rcx)
.p2align 4
.Lbb570:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb572
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp .Lbb570
.Lbb572:
	movq %rdx, %rax
.p2align 4
.Lbb573:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb583
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	subq $72, %rax
.p2align 4
.Lbb575:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb582
.p2align 4
.Lbb576:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb578
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb576
.Lbb578:
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
.p2align 4
.Lbb579:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb581
	addq $72, %rax
	jmp .Lbb579
.Lbb581:
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb573
.Lbb582:
	addq $-72, %rax
	jmp .Lbb575
.Lbb583:
	movq %rax, %rcx
	jmp .Lbb568
.Lbb584:
	addq $1, %rdx
	movq %rdx, (%rcx)
.p2align 4
.Lbb585:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb587
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -24(%rax)
	jmp .Lbb585
.Lbb587:
	xchgq %rax, %rcx
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
.p2align 4
.Lbb588:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb605
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	addq $16, %rax
.p2align 4
.Lbb590:
	movq (%rax), %rcx
	leaq -16(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb592
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	jmp .Lbb590
.Lbb592:
	movq %rdx, %rax
.p2align 4
.Lbb593:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb588
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	subq $72, %rax
.p2align 4
.Lbb595:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb604
.p2align 4
.Lbb596:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb598
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb596
.Lbb598:
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
.p2align 4
.Lbb599:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb603
.p2align 4
.Lbb600:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb602
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb600
.Lbb602:
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb593
.Lbb603:
	addq $72, %rax
	jmp .Lbb599
.Lbb604:
	subq $72, %rax
	jmp .Lbb595
.Lbb605:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $8, %rax
.p2align 4
.Lbb606:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb611
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-8, %rax
.p2align 4
.Lbb608:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb610
	addq $72, %rax
	jmp .Lbb608
.Lbb610:
	addq $-64, %rax
	jmp .Lbb606
.Lbb611:
	addq $64, %rax
	jmp .Lbb563
.Lbb612:
	addq $-72, %rax
.p2align 4
.Lbb613:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb615
	addq $-72, %rax
	jmp .Lbb613
.Lbb615:
	addq $32, %rax
.p2align 4
.Lbb616:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb618
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp .Lbb616
.Lbb618:
	movq %rdx, %rax
.p2align 4
.Lbb619:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb652
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
.p2align 4
.Lbb621:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb629
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $24, %rax
.p2align 4
.Lbb623:
	movq (%rax), %rcx
	leaq -16(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb625
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -16(%rax)
	jmp .Lbb623
.Lbb625:
	movq %rdx, %rax
.p2align 4
.Lbb626:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb628
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb626
.Lbb628:
	addq $64, %rax
	jmp .Lbb621
.Lbb629:
	leaq -64(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	subq $72, %rax
.p2align 4
.Lbb630:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb633
.p2align 4
.Lbb631:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb619
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb631
.Lbb633:
	addq $8, %rax
.p2align 4
.Lbb634:
	movq (%rax), %rdx
	leaq 8(%rax), %rcx
	testl %edx, %edx
	jnz .Lbb643
.p2align 4
.Lbb635:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	testl %edx, %edx
	jnz .Lbb639
.p2align 4
.Lbb636:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb638
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb636
.Lbb638:
	subq $96, %rax
	jmp .Lbb630
.Lbb639:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 32(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, 32(%rcx)
.p2align 4
.Lbb640:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb642
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	leaq -88(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb640
.Lbb642:
	addq $-8, %rax
	movq %rax, %rcx
	jmp .Lbb635
.Lbb643:
	addq $-1, %rdx
	movq %rdx, (%rax)
	movq 40(%rax), %rdx
	addq $1, %rdx
	movq %rdx, 40(%rax)
.p2align 4
.Lbb644:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	testl %edx, %edx
	jnz .Lbb648
.p2align 4
.Lbb645:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb647
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	leaq -88(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb645
.Lbb647:
	addq $-16, %rax
	jmp .Lbb634
.Lbb648:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 32(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 32(%rcx)
	leaq -80(%rcx), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
.p2align 4
.Lbb649:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb651
	addq $-8, %rax
	movq %rax, %rcx
	jmp .Lbb644
.Lbb651:
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb649
.Lbb652:
	addq $24, %rax
.p2align 4
.Lbb653:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb655
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp .Lbb653
.Lbb655:
	movq %rdx, %rax
.p2align 4
.Lbb656:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb561
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
.p2align 4
.Lbb658:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb666
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $16, %rax
.p2align 4
.Lbb660:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb662
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -8(%rax)
	jmp .Lbb660
.Lbb662:
	movq %rdx, %rax
.p2align 4
.Lbb663:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb665
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb663
.Lbb665:
	addq $64, %rax
	jmp .Lbb658
.Lbb666:
	leaq -64(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	subq $72, %rax
.p2align 4
.Lbb667:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb689
	leaq 8(%rax), %rcx
.p2align 4
.Lbb669:
	movq (%rcx), %rdx
	leaq 16(%rcx), %rax
	testl %edx, %edx
	jnz .Lbb679
.p2align 4
.Lbb670:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb675
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	subq $8, %rax
.p2align 4
.Lbb672:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb674
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	leaq -80(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb672
.Lbb674:
	addq $8, %rax
	jmp .Lbb670
.Lbb675:
	addq $-8, %rax
.p2align 4
.Lbb676:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb678
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb676
.Lbb678:
	addq $-88, %rax
	jmp .Lbb667
.Lbb679:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 40(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, 40(%rcx)
.p2align 4
.Lbb680:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb685
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	leaq -88(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	subq $8, %rax
.p2align 4
.Lbb682:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb684
	addq $8, %rax
	jmp .Lbb680
.Lbb684:
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb682
.Lbb685:
	addq $-8, %rax
.p2align 4
.Lbb686:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb688
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	leaq -80(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb686
.Lbb688:
	addq $-8, %rax
	movq %rax, %rcx
	jmp .Lbb669
.Lbb689:
	movq 48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 48(%rax)
	jmp .Lbb656
.Lbb690:
	movq %rdx, %rax
.p2align 4
.Lbb691:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb693
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp .Lbb691
.Lbb693:
	movq %rdx, %rcx
.p2align 4
.Lbb694:
	movq (%rcx), %rdx
	leaq 72(%rcx), %rax
	testl %edx, %edx
	jz .Lbb720
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 32(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, 32(%rcx)
.p2align 4
.Lbb696:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb698
	addq $72, %rax
	jmp .Lbb696
.Lbb698:
	addq $-72, %rax
.p2align 4
.Lbb699:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb719
	addq $8, %rax
.p2align 4
.Lbb701:
	movq (%rax), %rdx
	leaq 8(%rax), %rcx
	testl %edx, %edx
	jnz .Lbb710
.p2align 4
.Lbb702:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	testl %edx, %edx
	jnz .Lbb706
.p2align 4
.Lbb703:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb705
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb703
.Lbb705:
	subq $96, %rax
	jmp .Lbb699
.Lbb706:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 32(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, 32(%rcx)
.p2align 4
.Lbb707:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb709
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	leaq -88(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb707
.Lbb709:
	addq $-8, %rax
	movq %rax, %rcx
	jmp .Lbb702
.Lbb710:
	addq $-1, %rdx
	movq %rdx, (%rax)
	movq 40(%rax), %rdx
	addq $1, %rdx
	movq %rdx, 40(%rax)
.p2align 4
.Lbb711:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	testl %edx, %edx
	jnz .Lbb715
.p2align 4
.Lbb712:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb714
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	leaq -88(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb712
.Lbb714:
	addq $-16, %rax
	jmp .Lbb701
.Lbb715:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 32(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 32(%rcx)
	leaq -80(%rcx), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
.p2align 4
.Lbb716:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb718
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb716
.Lbb718:
	addq $-8, %rax
	movq %rax, %rcx
	jmp .Lbb711
.Lbb719:
	movq %rax, %rcx
	jmp .Lbb694
.Lbb720:
	xchgq %rax, %rcx
.p2align 4
.Lbb721:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jnz .Lbb1444
.p2align 4
.Lbb722:
	movq 24(%rax), %rdx
	testl %edx, %edx
	jnz .Lbb1443
.p2align 4
.Lbb723:
	movq 32(%rax), %rdx
	testl %edx, %edx
	jz .Lbb725
	addq $-1, %rdx
	movq %rdx, 32(%rax)
	jmp .Lbb723
.Lbb725:
	movq %rcx, %rax
.p2align 4
.Lbb726:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb732
.p2align 4
.Lbb727:
	movq 16(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb731
.p2align 4
.Lbb728:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb730
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb728
.Lbb730:
	addq $72, %rax
	jmp .Lbb726
.Lbb731:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb727
.Lbb732:
	addq $-72, %rax
.p2align 4
.Lbb733:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb735
	addq $-72, %rax
	jmp .Lbb733
.Lbb735:
	addq $72, %rax
.p2align 4
.Lbb736:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb744
	addq $40, %rax
.p2align 4
.Lbb738:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb740
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq -32(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb738
.Lbb740:
	addq $-32, %rax
.p2align 4
.Lbb741:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb743
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb741
.Lbb743:
	addq $64, %rax
	jmp .Lbb736
.Lbb744:
	addq $-72, %rax
.p2align 4
.Lbb745:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb747
	addq $-72, %rax
	jmp .Lbb745
.Lbb747:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	addq $15, %rdx
	movq %rdx, 72(%rcx)
.p2align 4
.Lbb748:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb772
.p2align 4
.Lbb749:
	movq (%rax), %rdx
	movq %rax, %rcx
	addq $72, %rax
	testl %edx, %edx
	jnz .Lbb749
	movq %rcx, %rax
	leaq 1(%rdx), %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb751:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb771
.p2align 4
.Lbb752:
	movq 16(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb770
.p2align 4
.Lbb753:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb769
.p2align 4
.Lbb754:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb768
.p2align 4
.Lbb755:
	movq 40(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb767
.p2align 4
.Lbb756:
	movq 48(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb766
.p2align 4
.Lbb757:
	movq 56(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb765
.p2align 4
.Lbb758:
	movq 64(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb764
.p2align 4
.Lbb759:
	movq 72(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb763
.p2align 4
.Lbb760:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb762
	addq $-72, %rax
	jmp .Lbb760
.Lbb762:
	movq %rax, %rcx
	addq $72, %rax
	movq 72(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 72(%rcx)
	jmp .Lbb748
.Lbb763:
	addq $-1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb759
.Lbb764:
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	jmp .Lbb758
.Lbb765:
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	jmp .Lbb757
.Lbb766:
	addq $-1, %rcx
	movq %rcx, 48(%rax)
	jmp .Lbb756
.Lbb767:
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp .Lbb755
.Lbb768:
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb754
.Lbb769:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb753
.Lbb770:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb752
.Lbb771:
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb751
.Lbb772:
	addq $1, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb773:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb775
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $72, %rax
	jmp .Lbb773
.Lbb775:
	addq $-72, %rax
.p2align 4
.Lbb776:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb778
	addq $-72, %rax
	jmp .Lbb776
.Lbb778:
	addq $72, %rax
.p2align 4
.Lbb779:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb808
	movq 8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	addq $40, %rax
.p2align 4
.Lbb781:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb783
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp .Lbb781
.Lbb783:
	movq %rdx, %rax
.p2align 4
.Lbb784:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb797
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	subq $8, %rax
.p2align 4
.Lbb786:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb794
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $16, %rax
.p2align 4
.Lbb788:
	movq (%rax), %rcx
	leaq -16(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb790
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	jmp .Lbb788
.Lbb790:
	movq %rdx, %rax
.p2align 4
.Lbb791:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb793
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb791
.Lbb793:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $72, %rax
	jmp .Lbb786
.Lbb794:
	addq $-64, %rax
.p2align 4
.Lbb795:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb784
	addq $-72, %rax
	jmp .Lbb795
.Lbb797:
	addq $72, %rax
.p2align 4
.Lbb798:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb800
	addq $72, %rax
	jmp .Lbb798
.Lbb800:
	subq $72, %rax
.p2align 4
.Lbb801:
	movq (%rax), %rcx
	addq $8, %rax
	testl %ecx, %ecx
	jz .Lbb805
.p2align 4
.Lbb802:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb804
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb802
.Lbb804:
	addq $-80, %rax
	jmp .Lbb801
.p2align 4
.Lbb805:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb807
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb805
.Lbb807:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	addq $56, %rax
	jmp .Lbb779
.Lbb808:
	addq $-72, %rax
.p2align 4
.Lbb809:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb825
.p2align 4
.Lbb810:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz .Lbb812
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp .Lbb810
.Lbb812:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $24, %rax
.p2align 4
.Lbb813:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb821
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	subq $16, %rax
.p2align 4
.Lbb815:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb817
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	jmp .Lbb815
.Lbb817:
	movq %rdx, %rax
.p2align 4
.Lbb818:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb820
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb818
.Lbb820:
	addq $24, %rax
	jmp .Lbb813
.Lbb821:
	addq $-16, %rax
.p2align 4
.Lbb822:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb824
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb822
.Lbb824:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	subq $80, %rax
	jmp .Lbb809
.Lbb825:
	addq $72, %rax
.p2align 4
.Lbb826:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb831
	addq $24, %rax
.p2align 4
.Lbb828:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb830
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -288(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -288(%rax)
	jmp .Lbb828
.Lbb830:
	addq $48, %rax
	jmp .Lbb826
.Lbb831:
	addq $-72, %rax
.p2align 4
.Lbb832:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1442
.p2align 4
.Lbb833:
	movq 40(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb835
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp .Lbb833
.Lbb835:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	addq $15, %rdx
	movq %rdx, 72(%rcx)
.p2align 4
.Lbb836:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb843
.p2align 4
.Lbb837:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb839
	addq $72, %rax
	jmp .Lbb837
.Lbb839:
	movq -72(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -72(%rax)
	subq $144, %rax
.p2align 4
.Lbb840:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb842
	addq $-72, %rax
	jmp .Lbb840
.Lbb842:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 72(%rcx)
	jmp .Lbb836
.Lbb843:
	addq $1, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb844:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb893
	addq $24, %rax
.p2align 4
.Lbb846:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb848
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -24(%rax)
	jmp .Lbb846
.Lbb848:
	xchgq %rdx, %rcx
	addq $1, %rdx
	movq %rdx, (%rax)
.p2align 4
.Lbb849:
	movq (%rcx), %rdx
	leaq 32(%rcx), %rax
	testl %edx, %edx
	jz .Lbb865
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 24(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 24(%rcx)
.p2align 4
.Lbb851:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb853
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp .Lbb851
.Lbb853:
	movq %rdx, %rax
.p2align 4
.Lbb854:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb864
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	subq $72, %rax
.p2align 4
.Lbb856:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb863
.p2align 4
.Lbb857:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb859
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb857
.Lbb859:
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
.p2align 4
.Lbb860:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb862
	addq $72, %rax
	jmp .Lbb860
.Lbb862:
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb854
.Lbb863:
	addq $-72, %rax
	jmp .Lbb856
.Lbb864:
	movq %rax, %rcx
	jmp .Lbb849
.Lbb865:
	addq $1, %rdx
	movq %rdx, (%rcx)
.p2align 4
.Lbb866:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb868
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -32(%rax)
	jmp .Lbb866
.Lbb868:
	xchgq %rax, %rcx
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
.p2align 4
.Lbb869:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb886
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	addq $24, %rax
.p2align 4
.Lbb871:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb873
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp .Lbb871
.Lbb873:
	movq %rdx, %rax
.p2align 4
.Lbb874:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb869
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	subq $72, %rax
.p2align 4
.Lbb876:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb885
.p2align 4
.Lbb877:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb879
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb877
.Lbb879:
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
.p2align 4
.Lbb880:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb884
.p2align 4
.Lbb881:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb883
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb881
.Lbb883:
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb874
.Lbb884:
	addq $72, %rax
	jmp .Lbb880
.Lbb885:
	addq $-72, %rax
	jmp .Lbb876
.Lbb886:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $8, %rax
.p2align 4
.Lbb887:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb892
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-8, %rax
.p2align 4
.Lbb889:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb891
	addq $72, %rax
	jmp .Lbb889
.Lbb891:
	addq $-64, %rax
	jmp .Lbb887
.Lbb892:
	addq $64, %rax
	jmp .Lbb844
.Lbb893:
	addq $-72, %rax
.p2align 4
.Lbb894:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb896
	addq $-72, %rax
	jmp .Lbb894
.Lbb896:
	addq $24, %rax
.p2align 4
.Lbb897:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb899
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp .Lbb897
.Lbb899:
	movq %rdx, %rax
.p2align 4
.Lbb900:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb931
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
.p2align 4
.Lbb902:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb910
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $32, %rax
.p2align 4
.Lbb904:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb906
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -24(%rax)
	jmp .Lbb904
.Lbb906:
	movq %rdx, %rax
.p2align 4
.Lbb907:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb909
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb907
.Lbb909:
	addq $64, %rax
	jmp .Lbb902
.Lbb910:
	movq -64(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -64(%rax)
	subq $72, %rax
.p2align 4
.Lbb911:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb900
	addq $8, %rax
.p2align 4
.Lbb913:
	movq (%rax), %rdx
	leaq 16(%rax), %rcx
	testl %edx, %edx
	jnz .Lbb922
.p2align 4
.Lbb914:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	testl %edx, %edx
	jnz .Lbb918
.p2align 4
.Lbb915:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb917
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	jmp .Lbb915
.Lbb917:
	addq $-104, %rax
	jmp .Lbb911
.Lbb918:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq -8(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, -8(%rcx)
.p2align 4
.Lbb919:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb921
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -16(%rax)
	leaq -96(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb919
.Lbb921:
	addq $-8, %rax
	movq %rax, %rcx
	jmp .Lbb914
.Lbb922:
	addq $-1, %rdx
	movq %rdx, (%rax)
	movq 8(%rax), %rdx
	addq $1, %rdx
	movq %rdx, 8(%rax)
.p2align 4
.Lbb923:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	testl %edx, %edx
	jnz .Lbb927
.p2align 4
.Lbb924:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb926
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -16(%rax)
	leaq -96(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb924
.Lbb926:
	addq $-24, %rax
	jmp .Lbb913
.Lbb927:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq -8(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rcx)
	leaq -88(%rcx), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
.p2align 4
.Lbb928:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb930
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	jmp .Lbb928
.Lbb930:
	addq $-8, %rax
	movq %rax, %rcx
	jmp .Lbb923
.Lbb931:
	addq $32, %rax
.p2align 4
.Lbb932:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb934
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp .Lbb932
.Lbb934:
	movq %rdx, %rcx
.p2align 4
.Lbb935:
	movq (%rcx), %rdx
	leaq 72(%rcx), %rax
	testl %edx, %edx
	jnz .Lbb1409
.p2align 4
.Lbb936:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb944
.p2align 4
.Lbb937:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb943
.p2align 4
.Lbb938:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb942
.p2align 4
.Lbb939:
	movq 40(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb941
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp .Lbb939
.Lbb941:
	addq $72, %rax
	jmp .Lbb936
.Lbb942:
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb938
.Lbb943:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb937
.Lbb944:
	addq $-72, %rax
.p2align 4
.Lbb945:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1408
.p2align 4
.Lbb946:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1407
.p2align 4
.Lbb947:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb949
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb947
.Lbb949:
	addq $72, %rax
.p2align 4
.Lbb950:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb958
	addq $56, %rax
.p2align 4
.Lbb952:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb954
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq -48(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb952
.Lbb954:
	addq $-48, %rax
.p2align 4
.Lbb955:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb957
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 48(%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb955
.Lbb957:
	addq $64, %rax
	jmp .Lbb950
.Lbb958:
	addq $-72, %rax
.p2align 4
.Lbb959:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb961
	addq $-72, %rax
	jmp .Lbb959
.Lbb961:
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $40, %rax
.p2align 4
.Lbb962:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb964
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -8(%rax)
	leaq -40(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb962
.Lbb964:
	addq $16, %rax
.p2align 4
.Lbb965:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb973
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-56, %rax
.p2align 4
.Lbb967:
	movq (%rax), %rcx
	leaq 40(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb969
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	movq 32(%rax), %rcx
	addq $2, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb967
.Lbb969:
	movq %rdx, %rax
.p2align 4
.Lbb970:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb972
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -40(%rax)
	jmp .Lbb970
.Lbb972:
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $16, %rax
	jmp .Lbb965
.Lbb973:
	addq $-16, %rax
.p2align 4
.Lbb974:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb976
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb974
.Lbb976:
	addq $-40, %rax
.p2align 4
.Lbb977:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb979
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	jmp .Lbb977
.Lbb979:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $32, %rax
.p2align 4
.Lbb980:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb982
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -32(%rax)
	jmp .Lbb980
.Lbb982:
	xchgq %rax, %rcx
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
.p2align 4
.Lbb983:
	movq (%rax), %rcx
	leaq 32(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1119
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
.p2align 4
.Lbb985:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1034
	addq $24, %rax
.p2align 4
.Lbb987:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb989
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -24(%rax)
	jmp .Lbb987
.Lbb989:
	xchgq %rdx, %rcx
	addq $1, %rdx
	movq %rdx, (%rax)
.p2align 4
.Lbb990:
	movq (%rcx), %rdx
	leaq 16(%rcx), %rax
	testl %edx, %edx
	jz .Lbb1006
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 24(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 24(%rcx)
.p2align 4
.Lbb992:
	movq (%rax), %rcx
	leaq -16(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb994
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	jmp .Lbb992
.Lbb994:
	movq %rdx, %rax
.p2align 4
.Lbb995:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1005
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	addq $-72, %rax
.p2align 4
.Lbb997:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1004
.p2align 4
.Lbb998:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1000
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb998
.Lbb1000:
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
.p2align 4
.Lbb1001:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1003
	addq $72, %rax
	jmp .Lbb1001
.Lbb1003:
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb995
.Lbb1004:
	addq $-72, %rax
	jmp .Lbb997
.Lbb1005:
	movq %rax, %rcx
	jmp .Lbb990
.Lbb1006:
	addq $1, %rdx
	movq %rdx, (%rcx)
.p2align 4
.Lbb1007:
	movq (%rax), %rcx
	leaq -16(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1009
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -16(%rax)
	jmp .Lbb1007
.Lbb1009:
	xchgq %rax, %rcx
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
.p2align 4
.Lbb1010:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1027
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	addq $24, %rax
.p2align 4
.Lbb1012:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1014
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp .Lbb1012
.Lbb1014:
	subq $24, %rax
.p2align 4
.Lbb1015:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1010
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	subq $72, %rax
.p2align 4
.Lbb1017:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1026
.p2align 4
.Lbb1018:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1020
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb1018
.Lbb1020:
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
.p2align 4
.Lbb1021:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1025
.p2align 4
.Lbb1022:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1024
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb1022
.Lbb1024:
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb1015
.Lbb1025:
	addq $72, %rax
	jmp .Lbb1021
.Lbb1026:
	addq $-72, %rax
	jmp .Lbb1017
.Lbb1027:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $8, %rax
.p2align 4
.Lbb1028:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1033
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-8, %rax
.p2align 4
.Lbb1030:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1032
	addq $72, %rax
	jmp .Lbb1030
.Lbb1032:
	subq $64, %rax
	jmp .Lbb1028
.Lbb1033:
	addq $64, %rax
	jmp .Lbb985
.Lbb1034:
	addq $-72, %rax
.p2align 4
.Lbb1035:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1037
	addq $-72, %rax
	jmp .Lbb1035
.Lbb1037:
	addq $24, %rax
.p2align 4
.Lbb1038:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1040
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp .Lbb1038
.Lbb1040:
	movq %rdx, %rax
.p2align 4
.Lbb1041:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1082
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
.p2align 4
.Lbb1043:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1051
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $16, %rax
.p2align 4
.Lbb1045:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1047
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -8(%rax)
	jmp .Lbb1045
.Lbb1047:
	movq %rdx, %rax
.p2align 4
.Lbb1048:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1050
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb1048
.Lbb1050:
	addq $64, %rax
	jmp .Lbb1043
.Lbb1051:
	movq -64(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -64(%rax)
	subq $72, %rax
.p2align 4
.Lbb1052:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1061
.p2align 4
.Lbb1053:
	movq 40(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1055
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp .Lbb1053
.Lbb1055:
	addq $56, %rax
.p2align 4
.Lbb1056:
	movq (%rax), %rcx
	leaq -56(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1058
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	jmp .Lbb1056
.Lbb1058:
	movq %rdx, %rax
.p2align 4
.Lbb1059:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1041
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 56(%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	jmp .Lbb1059
.Lbb1061:
	leaq 8(%rax), %rcx
.p2align 4
.Lbb1062:
	movq (%rcx), %rdx
	leaq 16(%rcx), %rax
	testl %edx, %edx
	jnz .Lbb1072
.p2align 4
.Lbb1063:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1068
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	subq $8, %rax
.p2align 4
.Lbb1065:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1067
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	leaq -80(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb1065
.Lbb1067:
	addq $8, %rax
	jmp .Lbb1063
.Lbb1068:
	addq $-8, %rax
.p2align 4
.Lbb1069:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1071
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb1069
.Lbb1071:
	addq $-88, %rax
	jmp .Lbb1052
.Lbb1072:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 32(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, 32(%rcx)
.p2align 4
.Lbb1073:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1078
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	leaq -88(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	subq $8, %rax
.p2align 4
.Lbb1075:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1077
	addq $8, %rax
	jmp .Lbb1073
.Lbb1077:
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb1075
.Lbb1078:
	addq $-8, %rax
.p2align 4
.Lbb1079:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1081
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	leaq -80(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb1079
.Lbb1081:
	addq $-8, %rax
	movq %rax, %rcx
	jmp .Lbb1062
.Lbb1082:
	addq $32, %rax
.p2align 4
.Lbb1083:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1085
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp .Lbb1083
.Lbb1085:
	movq %rdx, %rax
.p2align 4
.Lbb1086:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1089
.p2align 4
.Lbb1087:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb983
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb1087
.Lbb1089:
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
.p2align 4
.Lbb1090:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1098
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $24, %rax
.p2align 4
.Lbb1092:
	movq (%rax), %rcx
	leaq -16(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1094
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -16(%rax)
	jmp .Lbb1092
.Lbb1094:
	movq %rdx, %rax
.p2align 4
.Lbb1095:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1097
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb1095
.Lbb1097:
	addq $64, %rax
	jmp .Lbb1090
.Lbb1098:
	movq -64(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -64(%rax)
	subq $72, %rax
.p2align 4
.Lbb1099:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1086
	addq $8, %rax
.p2align 4
.Lbb1101:
	movq (%rax), %rdx
	leaq 8(%rax), %rcx
	testl %edx, %edx
	jnz .Lbb1110
.p2align 4
.Lbb1102:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	testl %edx, %edx
	jnz .Lbb1106
.p2align 4
.Lbb1103:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1105
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb1103
.Lbb1105:
	addq $-96, %rax
	jmp .Lbb1099
.Lbb1106:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 24(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, 24(%rcx)
.p2align 4
.Lbb1107:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1109
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	leaq -88(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb1107
.Lbb1109:
	addq $-8, %rax
	movq %rax, %rcx
	jmp .Lbb1102
.Lbb1110:
	addq $-1, %rdx
	movq %rdx, (%rax)
	movq 32(%rax), %rdx
	addq $1, %rdx
	movq %rdx, 32(%rax)
.p2align 4
.Lbb1111:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	testl %edx, %edx
	jnz .Lbb1115
.p2align 4
.Lbb1112:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1114
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	leaq -88(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb1112
.Lbb1114:
	addq $-16, %rax
	jmp .Lbb1101
.Lbb1115:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 24(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 24(%rcx)
	leaq -80(%rcx), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
.p2align 4
.Lbb1116:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1118
	addq $-8, %rax
	movq %rax, %rcx
	jmp .Lbb1111
.Lbb1118:
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb1116
.Lbb1119:
	movq %rdx, %rax
.p2align 4
.Lbb1120:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1122
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp .Lbb1120
.Lbb1122:
	movq %rdx, %rax
.p2align 4
.Lbb1123:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1157
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
.p2align 4
.Lbb1125:
	movq 40(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1127
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp .Lbb1125
.Lbb1127:
	addq $56, %rax
.p2align 4
.Lbb1128:
	movq (%rax), %rcx
	leaq -56(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1130
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	jmp .Lbb1128
.Lbb1130:
	movq %rdx, %rax
.p2align 4
.Lbb1131:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1133
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 56(%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	jmp .Lbb1131
.Lbb1133:
	addq $72, %rax
.p2align 4
.Lbb1134:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1136
	addq $72, %rax
	jmp .Lbb1134
.Lbb1136:
	addq $-72, %rax
.p2align 4
.Lbb1137:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1123
	addq $8, %rax
.p2align 4
.Lbb1139:
	movq (%rax), %rdx
	leaq 8(%rax), %rcx
	testl %edx, %edx
	jnz .Lbb1148
.p2align 4
.Lbb1140:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	testl %edx, %edx
	jnz .Lbb1144
.p2align 4
.Lbb1141:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1143
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb1141
.Lbb1143:
	subq $96, %rax
	jmp .Lbb1137
.Lbb1144:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 24(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, 24(%rcx)
.p2align 4
.Lbb1145:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1147
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	leaq -88(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb1145
.Lbb1147:
	addq $-8, %rax
	movq %rax, %rcx
	jmp .Lbb1140
.Lbb1148:
	addq $-1, %rdx
	movq %rdx, (%rax)
	movq 32(%rax), %rdx
	addq $1, %rdx
	movq %rdx, 32(%rax)
.p2align 4
.Lbb1149:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	testl %edx, %edx
	jnz .Lbb1153
.p2align 4
.Lbb1150:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1152
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	leaq -88(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb1150
.Lbb1152:
	addq $-16, %rax
	jmp .Lbb1139
.Lbb1153:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 24(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 24(%rcx)
	leaq -80(%rcx), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
.p2align 4
.Lbb1154:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1156
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb1154
.Lbb1156:
	addq $-8, %rax
	movq %rax, %rcx
	jmp .Lbb1149
.Lbb1157:
	addq $72, %rax
.p2align 4
.Lbb1158:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1164
.p2align 4
.Lbb1159:
	movq 16(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1163
.p2align 4
.Lbb1160:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1162
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb1160
.Lbb1162:
	addq $72, %rax
	jmp .Lbb1158
.Lbb1163:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb1159
.Lbb1164:
	addq $-72, %rax
.p2align 4
.Lbb1165:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1406
.p2align 4
.Lbb1166:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1405
.p2align 4
.Lbb1167:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1169
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb1167
.Lbb1169:
	addq $72, %rax
.p2align 4
.Lbb1170:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1178
	addq $40, %rax
.p2align 4
.Lbb1172:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1174
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp .Lbb1172
.Lbb1174:
	movq %rdx, %rax
.p2align 4
.Lbb1175:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1177
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb1175
.Lbb1177:
	addq $64, %rax
	jmp .Lbb1170
.Lbb1178:
	addq $-72, %rax
.p2align 4
.Lbb1179:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1181
	addq $-72, %rax
	jmp .Lbb1179
.Lbb1181:
	addq $72, %rax
.p2align 4
.Lbb1182:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1190
	addq $48, %rax
.p2align 4
.Lbb1184:
	movq (%rax), %rcx
	leaq -40(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1186
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -40(%rax)
	jmp .Lbb1184
.Lbb1186:
	movq %rdx, %rax
.p2align 4
.Lbb1187:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1189
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb1187
.Lbb1189:
	addq $64, %rax
	jmp .Lbb1182
.Lbb1190:
	addq $-72, %rax
.p2align 4
.Lbb1191:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1193
	addq $-72, %rax
	jmp .Lbb1191
.Lbb1193:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	addq $15, %rdx
	movq %rdx, 72(%rcx)
.p2align 4
.Lbb1194:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1218
.p2align 4
.Lbb1195:
	movq (%rax), %rdx
	movq %rax, %rcx
	addq $72, %rax
	testl %edx, %edx
	jnz .Lbb1195
	movq %rcx, %rax
	leaq 1(%rdx), %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb1197:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1217
.p2align 4
.Lbb1198:
	movq 16(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1216
.p2align 4
.Lbb1199:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1215
.p2align 4
.Lbb1200:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1214
.p2align 4
.Lbb1201:
	movq 40(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1213
.p2align 4
.Lbb1202:
	movq 48(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1212
.p2align 4
.Lbb1203:
	movq 56(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1211
.p2align 4
.Lbb1204:
	movq 64(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1210
.p2align 4
.Lbb1205:
	movq 72(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1209
.p2align 4
.Lbb1206:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1208
	addq $-72, %rax
	jmp .Lbb1206
.Lbb1208:
	movq %rax, %rcx
	addq $72, %rax
	movq 72(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 72(%rcx)
	jmp .Lbb1194
.Lbb1209:
	addq $-1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb1205
.Lbb1210:
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	jmp .Lbb1204
.Lbb1211:
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	jmp .Lbb1203
.Lbb1212:
	addq $-1, %rcx
	movq %rcx, 48(%rax)
	jmp .Lbb1202
.Lbb1213:
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp .Lbb1201
.Lbb1214:
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb1200
.Lbb1215:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb1199
.Lbb1216:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb1198
.Lbb1217:
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb1197
.Lbb1218:
	addq $1, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb1219:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1221
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $72, %rax
	jmp .Lbb1219
.Lbb1221:
	addq $-72, %rax
.p2align 4
.Lbb1222:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1224
	addq $-72, %rax
	jmp .Lbb1222
.Lbb1224:
	addq $72, %rax
.p2align 4
.Lbb1225:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1254
	movq 8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	addq $40, %rax
.p2align 4
.Lbb1227:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1229
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp .Lbb1227
.Lbb1229:
	movq %rdx, %rax
.p2align 4
.Lbb1230:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1243
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	subq $8, %rax
.p2align 4
.Lbb1232:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1240
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $16, %rax
.p2align 4
.Lbb1234:
	movq (%rax), %rcx
	leaq -16(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1236
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	jmp .Lbb1234
.Lbb1236:
	movq %rdx, %rax
.p2align 4
.Lbb1237:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1239
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb1237
.Lbb1239:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $72, %rax
	jmp .Lbb1232
.Lbb1240:
	addq $-64, %rax
.p2align 4
.Lbb1241:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1230
	addq $-72, %rax
	jmp .Lbb1241
.Lbb1243:
	addq $72, %rax
.p2align 4
.Lbb1244:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1246
	addq $72, %rax
	jmp .Lbb1244
.Lbb1246:
	addq $-72, %rax
.p2align 4
.Lbb1247:
	movq (%rax), %rcx
	addq $8, %rax
	testl %ecx, %ecx
	jz .Lbb1251
.p2align 4
.Lbb1248:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1250
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb1248
.Lbb1250:
	addq $-80, %rax
	jmp .Lbb1247
.p2align 4
.Lbb1251:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1253
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb1251
.Lbb1253:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	addq $56, %rax
	jmp .Lbb1225
.Lbb1254:
	addq $-72, %rax
.p2align 4
.Lbb1255:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1271
.p2align 4
.Lbb1256:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz .Lbb1258
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp .Lbb1256
.Lbb1258:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $32, %rax
.p2align 4
.Lbb1259:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1267
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	subq $24, %rax
.p2align 4
.Lbb1261:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1263
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -48(%rax)
	jmp .Lbb1261
.Lbb1263:
	movq %rdx, %rax
.p2align 4
.Lbb1264:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1266
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb1264
.Lbb1266:
	addq $32, %rax
	jmp .Lbb1259
.Lbb1267:
	addq $-24, %rax
.p2align 4
.Lbb1268:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1270
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb1268
.Lbb1270:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	subq $80, %rax
	jmp .Lbb1255
.Lbb1271:
	addq $72, %rax
.p2align 4
.Lbb1272:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1274
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $72, %rax
	jmp .Lbb1272
.Lbb1274:
	addq $-72, %rax
.p2align 4
.Lbb1275:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1277
	addq $-72, %rax
	jmp .Lbb1275
.Lbb1277:
	addq $72, %rax
.p2align 4
.Lbb1278:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1307
	movq 8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	addq $48, %rax
.p2align 4
.Lbb1280:
	movq (%rax), %rcx
	leaq -40(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1282
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -40(%rax)
	jmp .Lbb1280
.Lbb1282:
	movq %rdx, %rax
.p2align 4
.Lbb1283:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1296
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	subq $8, %rax
.p2align 4
.Lbb1285:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1293
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $24, %rax
.p2align 4
.Lbb1287:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1289
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp .Lbb1287
.Lbb1289:
	movq %rdx, %rax
.p2align 4
.Lbb1290:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1292
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb1290
.Lbb1292:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $72, %rax
	jmp .Lbb1285
.Lbb1293:
	addq $-64, %rax
.p2align 4
.Lbb1294:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1283
	addq $-72, %rax
	jmp .Lbb1294
.Lbb1296:
	addq $72, %rax
.p2align 4
.Lbb1297:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1299
	addq $72, %rax
	jmp .Lbb1297
.Lbb1299:
	addq $-72, %rax
.p2align 4
.Lbb1300:
	movq (%rax), %rcx
	addq $16, %rax
	testl %ecx, %ecx
	jz .Lbb1304
.p2align 4
.Lbb1301:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1303
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb1301
.Lbb1303:
	addq $-88, %rax
	jmp .Lbb1300
.p2align 4
.Lbb1304:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1306
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb1304
.Lbb1306:
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	addq $48, %rax
	jmp .Lbb1278
.Lbb1307:
	addq $-72, %rax
.p2align 4
.Lbb1308:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1324
.p2align 4
.Lbb1309:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz .Lbb1311
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp .Lbb1309
.Lbb1311:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $32, %rax
.p2align 4
.Lbb1312:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1320
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	subq $24, %rax
.p2align 4
.Lbb1314:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1316
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -48(%rax)
	jmp .Lbb1314
.Lbb1316:
	movq %rdx, %rax
.p2align 4
.Lbb1317:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1319
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb1317
.Lbb1319:
	addq $32, %rax
	jmp .Lbb1312
.Lbb1320:
	addq $-24, %rax
.p2align 4
.Lbb1321:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1323
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb1321
.Lbb1323:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	subq $80, %rax
	jmp .Lbb1308
.Lbb1324:
	addq $72, %rax
.p2align 4
.Lbb1325:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1330
	addq $32, %rax
.p2align 4
.Lbb1327:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1329
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -288(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -288(%rax)
	jmp .Lbb1327
.Lbb1329:
	addq $40, %rax
	jmp .Lbb1325
.Lbb1330:
	addq $-72, %rax
.p2align 4
.Lbb1331:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1333
	addq $-72, %rax
	jmp .Lbb1331
.Lbb1333:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	addq $15, %rdx
	movq %rdx, 72(%rcx)
.p2align 4
.Lbb1334:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1341
.p2align 4
.Lbb1335:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1337
	addq $72, %rax
	jmp .Lbb1335
.Lbb1337:
	movq -72(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -72(%rax)
	subq $144, %rax
.p2align 4
.Lbb1338:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1340
	addq $-72, %rax
	jmp .Lbb1338
.Lbb1340:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 72(%rcx)
	jmp .Lbb1334
.Lbb1341:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq 168(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 168(%rax)
	addq $144, %rax
.p2align 4
.Lbb1342:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1344
	addq $-72, %rax
	jmp .Lbb1342
.Lbb1344:
	addq $72, %rax
.p2align 4
.Lbb1345:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1394
	addq $24, %rax
.p2align 4
.Lbb1347:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1349
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -24(%rax)
	jmp .Lbb1347
.Lbb1349:
	xchgq %rdx, %rcx
	addq $1, %rdx
	movq %rdx, (%rax)
.p2align 4
.Lbb1350:
	movq (%rcx), %rdx
	leaq 32(%rcx), %rax
	testl %edx, %edx
	jz .Lbb1366
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 24(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 24(%rcx)
.p2align 4
.Lbb1352:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1354
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp .Lbb1352
.Lbb1354:
	movq %rdx, %rax
.p2align 4
.Lbb1355:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1365
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	subq $72, %rax
.p2align 4
.Lbb1357:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1364
.p2align 4
.Lbb1358:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1360
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb1358
.Lbb1360:
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
.p2align 4
.Lbb1361:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1363
	addq $72, %rax
	jmp .Lbb1361
.Lbb1363:
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb1355
.Lbb1364:
	addq $-72, %rax
	jmp .Lbb1357
.Lbb1365:
	movq %rax, %rcx
	jmp .Lbb1350
.Lbb1366:
	addq $1, %rdx
	movq %rdx, (%rcx)
.p2align 4
.Lbb1367:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1369
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -32(%rax)
	jmp .Lbb1367
.Lbb1369:
	xchgq %rax, %rcx
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
.p2align 4
.Lbb1370:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1387
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	addq $24, %rax
.p2align 4
.Lbb1372:
	movq (%rax), %rcx
	leaq -24(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1374
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp .Lbb1372
.Lbb1374:
	movq %rdx, %rax
.p2align 4
.Lbb1375:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1370
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 24(%rax)
	subq $72, %rax
.p2align 4
.Lbb1377:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1386
.p2align 4
.Lbb1378:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1380
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb1378
.Lbb1380:
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
.p2align 4
.Lbb1381:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1385
.p2align 4
.Lbb1382:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1384
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb1382
.Lbb1384:
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb1375
.Lbb1385:
	addq $72, %rax
	jmp .Lbb1381
.Lbb1386:
	addq $-72, %rax
	jmp .Lbb1377
.Lbb1387:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $8, %rax
.p2align 4
.Lbb1388:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1393
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-8, %rax
.p2align 4
.Lbb1390:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1392
	addq $72, %rax
	jmp .Lbb1390
.Lbb1392:
	addq $-64, %rax
	jmp .Lbb1388
.Lbb1393:
	addq $64, %rax
	jmp .Lbb1345
.Lbb1394:
	addq $-72, %rax
.p2align 4
.Lbb1395:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1397
	addq $-72, %rax
	jmp .Lbb1395
.Lbb1397:
	movq 16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	addq $32, %rax
.p2align 4
.Lbb1398:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1400
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -32(%rax)
	jmp .Lbb1398
.Lbb1400:
	movq %rdx, %rax
.p2align 4
.Lbb1401:
	movq (%rax), %rcx
	leaq 16(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb302
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
.p2align 4
.Lbb1403:
	movq 16(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1401
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb1403
.Lbb1405:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb1166
.Lbb1406:
	addq $-72, %rax
	jmp .Lbb1165
.Lbb1407:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb946
.Lbb1408:
	addq $-72, %rax
	jmp .Lbb945
.Lbb1409:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 32(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, 32(%rcx)
.p2align 4
.Lbb1410:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1418
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $24, %rax
.p2align 4
.Lbb1412:
	movq (%rax), %rcx
	leaq -16(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1414
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -16(%rax)
	jmp .Lbb1412
.Lbb1414:
	movq %rdx, %rax
.p2align 4
.Lbb1415:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1417
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb1415
.Lbb1417:
	addq $64, %rax
	jmp .Lbb1410
.Lbb1418:
	movq -64(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -64(%rax)
	subq $72, %rax
.p2align 4
.Lbb1419:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1441
	leaq 8(%rax), %rcx
.p2align 4
.Lbb1421:
	movq (%rcx), %rdx
	leaq 24(%rcx), %rax
	testl %edx, %edx
	jnz .Lbb1431
.p2align 4
.Lbb1422:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1427
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	subq $8, %rax
.p2align 4
.Lbb1424:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1426
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -8(%rax)
	leaq -88(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb1424
.Lbb1426:
	addq $8, %rax
	jmp .Lbb1422
.Lbb1427:
	addq $-8, %rax
.p2align 4
.Lbb1428:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1430
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	jmp .Lbb1428
.Lbb1430:
	addq $-96, %rax
	jmp .Lbb1419
.Lbb1431:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 8(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb1432:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1437
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -16(%rax)
	leaq -96(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	subq $8, %rax
.p2align 4
.Lbb1434:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1436
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	jmp .Lbb1434
.Lbb1436:
	addq $8, %rax
	jmp .Lbb1432
.Lbb1437:
	addq $-8, %rax
.p2align 4
.Lbb1438:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1440
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -8(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -8(%rax)
	leaq -88(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb1438
.Lbb1440:
	addq $-16, %rax
	movq %rax, %rcx
	jmp .Lbb1421
.Lbb1441:
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	movq %rax, %rcx
	jmp .Lbb935
.Lbb1442:
	addq $-72, %rax
	jmp .Lbb832
.Lbb1443:
	addq $-1, %rdx
	movq %rdx, 24(%rax)
	jmp .Lbb722
.Lbb1444:
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp .Lbb721
.Lbb1445:
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	jmp .Lbb554
.Lbb1446:
	addq $-72, %rax
	jmp .Lbb325
.Lbb1447:
	movq -16(%rdx), %rax
	addq $1, %rax
	movq %rax, -16(%rdx)
	leaq 16(%rdx), %rax
.p2align 4
.Lbb1448:
	movq (%rax), %rcx
	leaq -32(%rax), %rbx
	testl %ecx, %ecx
	jz .Lbb1450
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -32(%rax)
	jmp .Lbb1448
.Lbb1450:
	addq $1, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb1451:
	movq (%rbx), %rax
	leaq 32(%rbx), %r12
	testl %eax, %eax
	jz .Lbb1453
	addq $-1, %rax
	movq %rax, (%rbx)
	movq 32(%rbx), %rax
	addq $-1, %rax
	movq %rax, 32(%rbx)
	leaq -16(%rbx), %rax
	movq (%rax), %rdi
	callq putchar
	jmp .Lbb1451
.Lbb1453:
	movq %r12, %rbx
.p2align 4
.Lbb1454:
	movq (%rbx), %rax
	testl %eax, %eax
	jnz .Lbb1672
.p2align 4
.Lbb1455:
	movq -24(%rbx), %rcx
	testl %ecx, %ecx
	jnz .Lbb1671
.p2align 4
.Lbb1456:
	leaq -16(%rbx), %rcx
	movq (%rcx), %rcx
	testl %ecx, %ecx
	jnz .Lbb1670
.p2align 4
.Lbb1457:
	leaq -8(%rbx), %rcx
	movq (%rcx), %rcx
	testl %ecx, %ecx
	jnz .Lbb1669
.p2align 4
.Lbb1458:
	testl %eax, %eax
	jnz .Lbb1668
.p2align 4
.Lbb1459:
	movq 8(%rbx), %rax
	testl %eax, %eax
	jnz .Lbb1667
.p2align 4
.Lbb1460:
	movq 16(%rbx), %rax
	testl %eax, %eax
	jz .Lbb1462
	addq $-1, %rax
	movq %rax, 16(%rbx)
	jmp .Lbb1460
.Lbb1462:
	leaq 40(%rbx), %rax
.p2align 4
.Lbb1463:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1477
.p2align 4
.Lbb1464:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1476
.p2align 4
.Lbb1465:
	movq 16(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1475
.p2align 4
.Lbb1466:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1474
.p2align 4
.Lbb1467:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1473
.p2align 4
.Lbb1468:
	movq 40(%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1472
.p2align 4
.Lbb1469:
	movq 48(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1471
	addq $-1, %rcx
	movq %rcx, 48(%rax)
	jmp .Lbb1469
.Lbb1471:
	addq $72, %rax
	jmp .Lbb1463
.Lbb1472:
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp .Lbb1468
.Lbb1473:
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb1467
.Lbb1474:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb1466
.Lbb1475:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb1465
.Lbb1476:
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb1464
.Lbb1477:
	addq $-72, %rax
.p2align 4
.Lbb1478:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1480
	addq $-72, %rax
	jmp .Lbb1478
.Lbb1480:
	addq $72, %rax
.p2align 4
.Lbb1481:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1485
.p2align 4
.Lbb1482:
	movq 40(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1484
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp .Lbb1482
.Lbb1484:
	addq $72, %rax
	jmp .Lbb1481
.Lbb1485:
	addq $-72, %rax
.p2align 4
.Lbb1486:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1488
	addq $-72, %rax
	jmp .Lbb1486
.Lbb1488:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb1489:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1494
	addq $-1, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb1491:
	movq (%rax), %rcx
	leaq 72(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1493
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb1491
.Lbb1493:
	movq %rdx, %rax
	jmp .Lbb1489
.Lbb1494:
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	movq 104(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 104(%rax)
	subq $8, %rax
.p2align 4
.Lbb1495:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1497
	addq $-72, %rax
	jmp .Lbb1495
.Lbb1497:
	addq $56, %rax
.p2align 4
.Lbb1498:
	movq (%rax), %rcx
	leaq -56(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1500
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	jmp .Lbb1498
.Lbb1500:
	movq %rdx, %rax
.p2align 4
.Lbb1501:
	movq (%rax), %rcx
	leaq 56(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1522
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 56(%rax)
.p2align 4
.Lbb1503:
	testl %ecx, %ecx
	jz .Lbb1505
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	jmp .Lbb1503
.Lbb1505:
	addq $72, %rax
.p2align 4
.Lbb1506:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1508
	addq $72, %rax
	jmp .Lbb1506
.Lbb1508:
	subq $72, %rax
.p2align 4
.Lbb1509:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1501
	addq $56, %rax
.p2align 4
.Lbb1511:
	movq (%rax), %rcx
	leaq -48(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1513
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -48(%rax)
	jmp .Lbb1511
.Lbb1513:
	movq %rdx, %rax
.p2align 4
.Lbb1514:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1521
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 48(%rax)
	subq $8, %rax
.p2align 4
.Lbb1516:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1520
.p2align 4
.Lbb1517:
	movq 56(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1519
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	jmp .Lbb1517
.Lbb1519:
	addq $1, %rcx
	movq %rcx, 56(%rax)
	addq $80, %rax
	jmp .Lbb1514
.Lbb1520:
	addq $-72, %rax
	jmp .Lbb1516
.Lbb1521:
	subq $80, %rax
	jmp .Lbb1509
.Lbb1522:
	movq %rdx, %rax
.p2align 4
.Lbb1523:
	movq (%rax), %rcx
	leaq -56(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1525
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	jmp .Lbb1523
.Lbb1525:
	movq %rdx, %rcx
.p2align 4
.Lbb1526:
	movq (%rcx), %rax
	leaq 56(%rcx), %rdx
	testl %eax, %eax
	jz .Lbb1566
	addq $-1, %rax
	movq %rax, (%rcx)
	movq 56(%rcx), %rax
	addq $1, %rax
	movq %rax, 56(%rcx)
	leaq 72(%rcx), %rax
.p2align 4
.Lbb1528:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1536
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $40, %rax
.p2align 4
.Lbb1530:
	movq (%rax), %rcx
	leaq -32(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1532
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -32(%rax)
	jmp .Lbb1530
.Lbb1532:
	movq %rdx, %rax
.p2align 4
.Lbb1533:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1535
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb1533
.Lbb1535:
	addq $64, %rax
	jmp .Lbb1528
.Lbb1536:
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	subq $72, %rax
.p2align 4
.Lbb1537:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1542
	addq $40, %rax
.p2align 4
.Lbb1539:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1541
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb1539
.Lbb1541:
	addq $-112, %rax
	jmp .Lbb1537
.Lbb1542:
	addq $72, %rax
.p2align 4
.Lbb1543:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1545
	addq $72, %rax
	jmp .Lbb1543
.Lbb1545:
	leaq -72(%rax), %rcx
.p2align 4
.Lbb1546:
	movq (%rcx), %rdx
	leaq 56(%rcx), %rax
	testl %edx, %edx
	jz .Lbb1562
.p2align 4
.Lbb1547:
	movq 8(%rcx), %rsi
	testl %esi, %esi
	jz .Lbb1549
	addq $-1, %rsi
	movq %rsi, 8(%rcx)
	jmp .Lbb1547
.Lbb1549:
	addq $-1, %rdx
	movq %rdx, (%rcx)
.p2align 4
.Lbb1550:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1558
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	subq $48, %rax
.p2align 4
.Lbb1552:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1554
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp .Lbb1552
.Lbb1554:
	movq %rdx, %rax
.p2align 4
.Lbb1555:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1557
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb1555
.Lbb1557:
	addq $56, %rax
	jmp .Lbb1550
.Lbb1558:
	addq $-48, %rax
.p2align 4
.Lbb1559:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1561
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 48(%rax)
	jmp .Lbb1559
.Lbb1561:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	leaq -80(%rax), %rcx
	jmp .Lbb1546
.Lbb1562:
	movq 56(%rcx), %rax
	addq $-1, %rax
	movq %rax, 56(%rcx)
.p2align 4
.Lbb1563:
	movq 24(%rcx), %rax
	testl %eax, %eax
	jz .Lbb1565
	addq $-1, %rax
	movq %rax, 24(%rcx)
	jmp .Lbb1563
.Lbb1565:
	addq $1, %rax
	movq %rax, 24(%rcx)
	jmp .Lbb1526
.Lbb1566:
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
.p2align 4
.Lbb1567:
	movq (%rax), %rcx
	leaq -56(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1569
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -56(%rax)
	jmp .Lbb1567
.Lbb1569:
	xchgq %rax, %rcx
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
.p2align 4
.Lbb1570:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1666
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	addq $72, %rax
.p2align 4
.Lbb1572:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1577
	addq $40, %rax
.p2align 4
.Lbb1574:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1576
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb1574
.Lbb1576:
	addq $32, %rax
	jmp .Lbb1572
.Lbb1577:
	addq $-72, %rax
.p2align 4
.Lbb1578:
	movq (%rax), %rcx
	leaq 8(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1593
.p2align 4
.Lbb1579:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz .Lbb1581
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp .Lbb1579
.Lbb1581:
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq 56(%rax), %rcx
.p2align 4
.Lbb1582:
	movq (%rcx), %rdx
	leaq -48(%rcx), %rax
	testl %edx, %edx
	jnz .Lbb1586
.p2align 4
.Lbb1583:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1585
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 48(%rax)
	jmp .Lbb1583
.Lbb1585:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	subq $80, %rax
	jmp .Lbb1578
.Lbb1586:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq -56(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, -56(%rcx)
.p2align 4
.Lbb1587:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1589
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -24(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -24(%rax)
	jmp .Lbb1587
.Lbb1589:
	movq %rdx, %rax
.p2align 4
.Lbb1590:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1592
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb1590
.Lbb1592:
	addq $56, %rax
	movq %rax, %rcx
	jmp .Lbb1582
.Lbb1593:
	movq %rax, %rcx
	movq %rdx, %rax
	movq 8(%rcx), %rdx
	addq $5, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb1594:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1599
	addq $-1, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb1596:
	movq (%rax), %rcx
	leaq 72(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1598
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb1596
.Lbb1598:
	movq %rdx, %rax
	jmp .Lbb1594
.Lbb1599:
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
	subq $8, %rax
.p2align 4
.Lbb1600:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1602
	addq $-72, %rax
	jmp .Lbb1600
.Lbb1602:
	addq $72, %rax
.p2align 4
.Lbb1603:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1652
	addq $40, %rax
.p2align 4
.Lbb1605:
	movq (%rax), %rcx
	leaq -40(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1607
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -40(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -40(%rax)
	jmp .Lbb1605
.Lbb1607:
	xchgq %rdx, %rcx
	addq $1, %rdx
	movq %rdx, (%rax)
.p2align 4
.Lbb1608:
	movq (%rcx), %rdx
	leaq 56(%rcx), %rax
	testl %edx, %edx
	jz .Lbb1624
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 40(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 40(%rcx)
.p2align 4
.Lbb1610:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1612
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	jmp .Lbb1610
.Lbb1612:
	subq $56, %rax
.p2align 4
.Lbb1613:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1623
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 56(%rax)
	subq $72, %rax
.p2align 4
.Lbb1615:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1622
.p2align 4
.Lbb1616:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1618
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb1616
.Lbb1618:
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
.p2align 4
.Lbb1619:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1621
	addq $72, %rax
	jmp .Lbb1619
.Lbb1621:
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb1613
.Lbb1622:
	addq $-72, %rax
	jmp .Lbb1615
.Lbb1623:
	movq %rax, %rcx
	jmp .Lbb1608
.Lbb1624:
	addq $1, %rdx
	movq %rdx, (%rcx)
.p2align 4
.Lbb1625:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1627
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq -56(%rax), %rdx
	movq (%rdx), %rcx
	addq $-1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb1625
.Lbb1627:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $-56, %rax
.p2align 4
.Lbb1628:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1645
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	addq $40, %rax
.p2align 4
.Lbb1630:
	movq (%rax), %rcx
	leaq -40(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1632
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -40(%rax)
	jmp .Lbb1630
.Lbb1632:
	movq %rdx, %rax
.p2align 4
.Lbb1633:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1628
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	subq $72, %rax
.p2align 4
.Lbb1635:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1644
.p2align 4
.Lbb1636:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1638
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb1636
.Lbb1638:
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
.p2align 4
.Lbb1639:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1643
.p2align 4
.Lbb1640:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1642
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb1640
.Lbb1642:
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb1633
.Lbb1643:
	addq $72, %rax
	jmp .Lbb1639
.Lbb1644:
	subq $72, %rax
	jmp .Lbb1635
.Lbb1645:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $8, %rax
.p2align 4
.Lbb1646:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1651
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-8, %rax
.p2align 4
.Lbb1648:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1650
	addq $72, %rax
	jmp .Lbb1648
.Lbb1650:
	addq $-64, %rax
	jmp .Lbb1646
.Lbb1651:
	addq $64, %rax
	jmp .Lbb1603
.Lbb1652:
	subq $72, %rax
.p2align 4
.Lbb1653:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1665
.p2align 4
.Lbb1654:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1656
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb1654
.Lbb1656:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $5, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb1657:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1662
	addq $-1, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb1659:
	movq (%rax), %rcx
	leaq 72(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1661
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb1659
.Lbb1661:
	movq %rdx, %rax
	jmp .Lbb1657
.Lbb1662:
	movq 32(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	subq $8, %rax
.p2align 4
.Lbb1663:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1570
	subq $72, %rax
	jmp .Lbb1663
.Lbb1665:
	addq $-72, %rax
	jmp .Lbb1653
.Lbb1666:
	leaq 24(%rax), %rcx
	jmp .Lbb59
.Lbb1667:
	addq $-1, %rax
	movq %rax, 8(%rbx)
	jmp .Lbb1459
.Lbb1668:
	addq $-1, %rax
	movq %rax, (%rbx)
	jmp .Lbb1458
.Lbb1669:
	addq $-1, %rcx
	leaq -8(%rbx), %rdx
	movq %rcx, (%rdx)
	jmp .Lbb1457
.Lbb1670:
	addq $-1, %rcx
	leaq -16(%rbx), %rdx
	movq %rcx, (%rdx)
	jmp .Lbb1456
.Lbb1671:
	addq $-1, %rcx
	movq %rcx, -24(%rbx)
	jmp .Lbb1455
.Lbb1672:
	addq $-1, %rax
	movq %rax, (%rbx)
	movq -56(%rbx), %rdi
	callq putchar
	jmp .Lbb1454
.Lbb1673:
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 32(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 32(%rax)
.p2align 4
.Lbb1674:
	movq 16(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb301
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb1674
.Lbb1676:
	addq $-1, %rax
	movq %rax, (%rcx)
	jmp .Lbb60
.Lbb1677:
	movq -32(%rcx), %rdi
	callq putchar
.p2align 4
.Lbb1678:
	movq (%rbx), %rax
	testl %eax, %eax
	jz .Lbb1682
.p2align 4
.Lbb1679:
	movq 48(%rbx), %rax
	testl %eax, %eax
	jz .Lbb1681
	addq $-1, %rax
	movq %rax, 48(%rbx)
	jmp .Lbb1679
.Lbb1681:
	addq $72, %rbx
	jmp .Lbb1678
.Lbb1682:
	leaq -72(%rbx), %rax
.p2align 4
.Lbb1683:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1685
	addq $-72, %rax
	jmp .Lbb1683
.Lbb1685:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb1686:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1691
	addq $-1, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb1688:
	movq (%rax), %rcx
	leaq 72(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1690
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb1688
.Lbb1690:
	movq %rdx, %rax
	jmp .Lbb1686
.Lbb1691:
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	movq 112(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 112(%rax)
	subq $8, %rax
.p2align 4
.Lbb1692:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1694
	addq $-72, %rax
	jmp .Lbb1692
.Lbb1694:
	addq $64, %rax
.p2align 4
.Lbb1695:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1697
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq -64(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb1695
.Lbb1697:
	addq $-64, %rax
.p2align 4
.Lbb1698:
	movq (%rax), %rcx
	leaq 64(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1719
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 64(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 64(%rax)
.p2align 4
.Lbb1700:
	testl %ecx, %ecx
	jz .Lbb1702
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	jmp .Lbb1700
.Lbb1702:
	addq $72, %rax
.p2align 4
.Lbb1703:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1705
	addq $72, %rax
	jmp .Lbb1703
.Lbb1705:
	addq $-72, %rax
.p2align 4
.Lbb1706:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1698
	addq $64, %rax
.p2align 4
.Lbb1708:
	movq (%rax), %rcx
	leaq -56(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1710
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -56(%rax)
	jmp .Lbb1708
.Lbb1710:
	movq %rdx, %rax
.p2align 4
.Lbb1711:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1718
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 56(%rax)
	subq $8, %rax
.p2align 4
.Lbb1713:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1717
.p2align 4
.Lbb1714:
	movq 64(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1716
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	jmp .Lbb1714
.Lbb1716:
	addq $1, %rcx
	movq %rcx, 64(%rax)
	addq $80, %rax
	jmp .Lbb1711
.Lbb1717:
	addq $-72, %rax
	jmp .Lbb1713
.Lbb1718:
	addq $-80, %rax
	jmp .Lbb1706
.Lbb1719:
	movq %rdx, %rax
.p2align 4
.Lbb1720:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1722
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq -64(%rax), %rdx
	movq (%rdx), %rcx
	addq $1, %rcx
	movq %rcx, (%rdx)
	jmp .Lbb1720
.Lbb1722:
	leaq -64(%rax), %rcx
.p2align 4
.Lbb1723:
	movq (%rcx), %rax
	leaq 64(%rcx), %rdx
	testl %eax, %eax
	jz .Lbb1763
	addq $-1, %rax
	movq %rax, (%rcx)
	movq 64(%rcx), %rax
	addq $1, %rax
	movq %rax, 64(%rcx)
	leaq 72(%rcx), %rax
.p2align 4
.Lbb1725:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1733
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	addq $48, %rax
.p2align 4
.Lbb1727:
	movq (%rax), %rcx
	leaq -40(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1729
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -40(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -40(%rax)
	jmp .Lbb1727
.Lbb1729:
	movq %rdx, %rax
.p2align 4
.Lbb1730:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1732
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	jmp .Lbb1730
.Lbb1732:
	addq $64, %rax
	jmp .Lbb1725
.Lbb1733:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	subq $72, %rax
.p2align 4
.Lbb1734:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1739
	addq $48, %rax
.p2align 4
.Lbb1736:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1738
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb1736
.Lbb1738:
	addq $-120, %rax
	jmp .Lbb1734
.Lbb1739:
	addq $72, %rax
.p2align 4
.Lbb1740:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1742
	addq $72, %rax
	jmp .Lbb1740
.Lbb1742:
	leaq -72(%rax), %rcx
.p2align 4
.Lbb1743:
	movq (%rcx), %rdx
	leaq 64(%rcx), %rax
	testl %edx, %edx
	jz .Lbb1759
.p2align 4
.Lbb1744:
	movq 8(%rcx), %rsi
	testl %esi, %esi
	jz .Lbb1746
	addq $-1, %rsi
	movq %rsi, 8(%rcx)
	jmp .Lbb1744
.Lbb1746:
	addq $-1, %rdx
	movq %rdx, (%rcx)
.p2align 4
.Lbb1747:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1755
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -64(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -64(%rax)
	subq $56, %rax
.p2align 4
.Lbb1749:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1751
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	jmp .Lbb1749
.Lbb1751:
	movq %rdx, %rax
.p2align 4
.Lbb1752:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1754
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb1752
.Lbb1754:
	addq $64, %rax
	jmp .Lbb1747
.Lbb1755:
	addq $-56, %rax
.p2align 4
.Lbb1756:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1758
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 56(%rax)
	jmp .Lbb1756
.Lbb1758:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	leaq -80(%rax), %rcx
	jmp .Lbb1743
.Lbb1759:
	movq 64(%rcx), %rax
	addq $-1, %rax
	movq %rax, 64(%rcx)
.p2align 4
.Lbb1760:
	movq 24(%rcx), %rax
	testl %eax, %eax
	jz .Lbb1762
	addq $-1, %rax
	movq %rax, 24(%rcx)
	jmp .Lbb1760
.Lbb1762:
	addq $1, %rax
	movq %rax, 24(%rcx)
	jmp .Lbb1723
.Lbb1763:
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
.p2align 4
.Lbb1764:
	movq (%rax), %rcx
	leaq -64(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1766
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -64(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -64(%rax)
	jmp .Lbb1764
.Lbb1766:
	xchgq %rax, %rcx
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
.p2align 4
.Lbb1767:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1863
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 64(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	addq $72, %rax
.p2align 4
.Lbb1769:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1774
	addq $48, %rax
.p2align 4
.Lbb1771:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1773
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 16(%rax)
	jmp .Lbb1771
.Lbb1773:
	addq $24, %rax
	jmp .Lbb1769
.Lbb1774:
	addq $-72, %rax
.p2align 4
.Lbb1775:
	movq (%rax), %rcx
	leaq 8(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1790
.p2align 4
.Lbb1776:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz .Lbb1778
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp .Lbb1776
.Lbb1778:
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq 64(%rax), %rcx
.p2align 4
.Lbb1779:
	movq (%rcx), %rdx
	leaq -56(%rcx), %rax
	testl %edx, %edx
	jnz .Lbb1783
.p2align 4
.Lbb1780:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1782
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 56(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 56(%rax)
	jmp .Lbb1780
.Lbb1782:
	movq -8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -8(%rax)
	subq $80, %rax
	jmp .Lbb1775
.Lbb1783:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq -64(%rcx), %rdx
	addq $1, %rdx
	movq %rdx, -64(%rcx)
.p2align 4
.Lbb1784:
	movq (%rax), %rcx
	leaq -8(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1786
	movq -8(%rax), %rdx
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -16(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -16(%rax)
	jmp .Lbb1784
.Lbb1786:
	movq %rdx, %rax
.p2align 4
.Lbb1787:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1789
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb1787
.Lbb1789:
	addq $64, %rax
	movq %rax, %rcx
	jmp .Lbb1779
.Lbb1790:
	movq %rax, %rcx
	movq %rdx, %rax
	movq 8(%rcx), %rdx
	addq $5, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb1791:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1796
	addq $-1, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb1793:
	movq (%rax), %rcx
	leaq 72(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1795
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb1793
.Lbb1795:
	movq %rdx, %rax
	jmp .Lbb1791
.Lbb1796:
	movq 40(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 40(%rax)
	movq 256(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 256(%rax)
	addq $208, %rax
.p2align 4
.Lbb1797:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1799
	addq $-72, %rax
	jmp .Lbb1797
.Lbb1799:
	addq $72, %rax
.p2align 4
.Lbb1800:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1849
	addq $48, %rax
.p2align 4
.Lbb1802:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1804
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -48(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -48(%rax)
	jmp .Lbb1802
.Lbb1804:
	addq $1, %rcx
	movq %rcx, (%rax)
	leaq -48(%rax), %rcx
.p2align 4
.Lbb1805:
	movq (%rcx), %rdx
	leaq 64(%rcx), %rax
	testl %edx, %edx
	jz .Lbb1821
	addq $-1, %rdx
	movq %rdx, (%rcx)
	movq 48(%rcx), %rdx
	addq $-1, %rdx
	movq %rdx, 48(%rcx)
.p2align 4
.Lbb1807:
	movq (%rax), %rcx
	leaq -64(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1809
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -64(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -64(%rax)
	jmp .Lbb1807
.Lbb1809:
	movq %rdx, %rax
.p2align 4
.Lbb1810:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1820
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 64(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 64(%rax)
	subq $72, %rax
.p2align 4
.Lbb1812:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1819
.p2align 4
.Lbb1813:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1815
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb1813
.Lbb1815:
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
.p2align 4
.Lbb1816:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1818
	addq $72, %rax
	jmp .Lbb1816
.Lbb1818:
	movq 8(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb1810
.Lbb1819:
	subq $72, %rax
	jmp .Lbb1812
.Lbb1820:
	movq %rax, %rcx
	jmp .Lbb1805
.Lbb1821:
	addq $1, %rdx
	movq %rdx, (%rcx)
.p2align 4
.Lbb1822:
	movq (%rax), %rcx
	leaq -64(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1824
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -64(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, -64(%rax)
	jmp .Lbb1822
.Lbb1824:
	xchgq %rax, %rcx
	xchgq %rdx, %rax
	addq $1, %rdx
	movq %rdx, (%rcx)
.p2align 4
.Lbb1825:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1842
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 64(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	addq $48, %rax
.p2align 4
.Lbb1827:
	movq (%rax), %rcx
	leaq -48(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1829
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq -48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, -48(%rax)
	jmp .Lbb1827
.Lbb1829:
	movq %rdx, %rax
.p2align 4
.Lbb1830:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1825
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 48(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 48(%rax)
	subq $72, %rax
.p2align 4
.Lbb1832:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1841
.p2align 4
.Lbb1833:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1835
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp .Lbb1833
.Lbb1835:
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
.p2align 4
.Lbb1836:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1840
.p2align 4
.Lbb1837:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1839
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb1837
.Lbb1839:
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp .Lbb1830
.Lbb1840:
	addq $72, %rax
	jmp .Lbb1836
.Lbb1841:
	addq $-72, %rax
	jmp .Lbb1832
.Lbb1842:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $8, %rax
.p2align 4
.Lbb1843:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1848
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-8, %rax
.p2align 4
.Lbb1845:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1847
	addq $72, %rax
	jmp .Lbb1845
.Lbb1847:
	addq $-64, %rax
	jmp .Lbb1843
.Lbb1848:
	addq $64, %rax
	jmp .Lbb1800
.Lbb1849:
	addq $-72, %rax
.p2align 4
.Lbb1850:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz .Lbb1862
.p2align 4
.Lbb1851:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1853
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp .Lbb1851
.Lbb1853:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	leaq 4(%rdx), %rsi
	movq %rsi, 8(%rcx)
	addq $5, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb1854:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1859
	addq $-1, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb1856:
	movq (%rax), %rcx
	leaq 72(%rax), %rdx
	testl %ecx, %ecx
	jz .Lbb1858
	addq $-1, %rcx
	movq %rcx, (%rax)
	movq 72(%rax), %rcx
	addq $1, %rcx
	movq %rcx, 72(%rax)
	jmp .Lbb1856
.Lbb1858:
	movq %rdx, %rax
	jmp .Lbb1854
.Lbb1859:
	movq 40(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	movq 256(%rax), %rcx
	addq $-1, %rcx
	movq %rcx, 256(%rax)
	addq $208, %rax
.p2align 4
.Lbb1860:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz .Lbb1767
	subq $72, %rax
	jmp .Lbb1860
.Lbb1862:
	addq $-72, %rax
	jmp .Lbb1850
.Lbb1863:
	addq $24, %rax
	jmp .Lbb33
.Lbb1864:
	addq $-72, %rax
	jmp .Lbb40
.Lbb1865:
	xorl %eax, %eax
	popq %r12
	popq %rbx
	leave
	ret
.Lbb1866:
	addq $-72, %rax
	jmp .Lbb17
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
