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
	movl $0, %esi
	leaq -4096(%rbp), %rdi
	callq memset
	movq -4088(%rbp), %rax
	addq $7, %rax
	movq %rax, -4088(%rbp)
	leaq -4096(%rbp), %rax
	addq $16, %rax
	movq -4080(%rbp), %rcx
	addq $10, %rcx
	movq %rcx, -4080(%rbp)
.p2align 4
.Lbb1:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb3
	movq -8(%rax), %rdx
	addq $5, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb1
.Lbb3:
	xchgq %rax, %rcx
	addq $7, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb5:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb7
	movq -8(%rax), %rdx
	addq $5, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb5
.Lbb7:
	xchgq %rax, %rcx
	addq $10, %rax
	movq %rax, (%rcx)
	movq 8(%rcx), %rax
	addq $9, %rax
	movq %rax, 8(%rcx)
	leaq 24(%rcx), %rax
	movq 24(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 24(%rcx)
.p2align 4
.Lbb9:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb11
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb9
.Lbb11:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $14, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb13:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb15
	movq -8(%rax), %rdx
	addq $7, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb13
.Lbb15:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb17:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb19
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb17
.Lbb19:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb21:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb23
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb21
.Lbb23:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb25:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb27
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb25
.Lbb27:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb29:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb31
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb29
.Lbb31:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb33:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb35
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb33
.Lbb35:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb37:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb39
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb37
.Lbb39:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb41:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb43
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb41
.Lbb43:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb45:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb47
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb45
.Lbb47:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb49:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb51
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb49
.Lbb51:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb53:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb55
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb53
.Lbb55:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $14, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb57:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb59
	movq -8(%rax), %rdx
	addq $7, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb57
.Lbb59:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb61:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb63
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb61
.Lbb63:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb65:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb67
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb65
.Lbb67:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb69:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb71
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb69
.Lbb71:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb73:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb75
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb73
.Lbb75:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb77:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb79
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb77
.Lbb79:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb81:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb83
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb81
.Lbb83:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb85:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb87
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb85
.Lbb87:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb89:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb91
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb89
.Lbb91:
	xchgq %rax, %rcx
	addq $4, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb93:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb95
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb93
.Lbb95:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb97:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb99
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb97
.Lbb99:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb101:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb103
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb101
.Lbb103:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb105:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb107
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb105
.Lbb107:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb109:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb111
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb109
.Lbb111:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb113:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb115
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb113
.Lbb115:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb117:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb119
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb117
.Lbb119:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $5, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb121:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb123
	movq -8(%rax), %rdx
	addq $2, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb121
.Lbb123:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb125:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb127
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb125
.Lbb127:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb129:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb131
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb129
.Lbb131:
	xchgq %rax, %rcx
	addq $3, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb133:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb135
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb133
.Lbb135:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb137:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb139
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb137
.Lbb139:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb141:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb143
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb141
.Lbb143:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb145:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb147
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb145
.Lbb147:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb149:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb151
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb149
.Lbb151:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb153:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb155
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb153
.Lbb155:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb157:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb159
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb157
.Lbb159:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb161:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb163
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb161
.Lbb163:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb165:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb167
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb165
.Lbb167:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb169:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb171
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb169
.Lbb171:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb173:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb175
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb173
.Lbb175:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb177:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb179
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb177
.Lbb179:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb181:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb183
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb181
.Lbb183:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb185:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb187
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb185
.Lbb187:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb189:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb191
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb189
.Lbb191:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb193:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb195
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb193
.Lbb195:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb197:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb199
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb197
.Lbb199:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb201:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb203
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb201
.Lbb203:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb205:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb207
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb205
.Lbb207:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb209:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb211
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb209
.Lbb211:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb213:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb215
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb213
.Lbb215:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb217:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb219
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb217
.Lbb219:
	xchgq %rax, %rcx
	addq $2, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb221:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb223
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb221
.Lbb223:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $8, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb225:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb227
	movq -8(%rax), %rdx
	addq $4, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb225
.Lbb227:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $12, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb229:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb231
	movq -8(%rax), %rdx
	addq $8, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb229
.Lbb231:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $19, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb233:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb235
	movq -8(%rax), %rdx
	addq $6, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb233
.Lbb235:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, (%rcx)
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb237:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb239
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb237
.Lbb239:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $13, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb241:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb243
	movq -8(%rax), %rdx
	addq $9, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb241
.Lbb243:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $11, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb245:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb247
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb245
.Lbb247:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $10, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb249:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb251
	movq -8(%rax), %rdx
	addq $10, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb249
.Lbb251:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	addq $5, %rdx
	movq %rdx, 8(%rcx)
.p2align 4
.Lbb253:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb255
	movq -8(%rax), %rdx
	addq $2, %rdx
	movq %rdx, -8(%rax)
	addq $-1, %rcx
	movq %rcx, (%rax)
	jmp .Lbb253
.Lbb255:
	addq $13, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb256:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb258
	addq $-8, %rax
	jmp .Lbb256
.Lbb258:
	addq $32, %rax
.p2align 4
.Lbb259:
	movq (%rax), %rcx
	leaq -8(%rax), %rbx
	cmpl $0, %ecx
	jz .Lbb291
.p2align 4
.Lbb260:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb280
.p2align 4
.Lbb261:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb263
	addq $8, %rbx
	jmp .Lbb261
.Lbb263:
	movq %rbx, %r12
	addq $-16, %rbx
	movq -16(%r12), %rdi
	callq putchar
	movq -16(%r12), %rdi
	callq putchar
.p2align 4
.Lbb264:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb266
	addq $-8, %rbx
	jmp .Lbb264
.Lbb266:
	movq %rbx, %r12
	movq 8(%r12), %rdi
	callq putchar
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 96(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 168(%r12), %rdi
	callq putchar
	movq 176(%r12), %rdi
	callq putchar
	movq 184(%r12), %rdi
	callq putchar
	movq 192(%r12), %rdi
	callq putchar
	movq 200(%r12), %rdi
	callq putchar
	movq 208(%r12), %rdi
	callq putchar
	movq 216(%r12), %rdi
	callq putchar
	movq 224(%r12), %rdi
	callq putchar
	movq 232(%r12), %rdi
	callq putchar
	movq 240(%r12), %rdi
	callq putchar
	movq 248(%r12), %rdi
	callq putchar
	movq 256(%r12), %rdi
	callq putchar
	leaq 264(%r12), %rbx
	movq 264(%r12), %rdi
	callq putchar
.p2align 4
.Lbb268:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb270
	addq $-8, %rbx
	jmp .Lbb268
.Lbb270:
	movq %rbx, %r12
	movq 8(%r12), %rdi
	callq putchar
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 96(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 264(%r12), %rdi
	callq putchar
	movq 272(%r12), %rdi
	callq putchar
	movq 280(%r12), %rdi
	callq putchar
	movq 288(%r12), %rdi
	callq putchar
	movq 296(%r12), %rdi
	callq putchar
	movq 304(%r12), %rdi
	callq putchar
	movq 312(%r12), %rdi
	callq putchar
	movq 320(%r12), %rdi
	callq putchar
	movq 328(%r12), %rdi
	callq putchar
	movq 336(%r12), %rdi
	callq putchar
	movq 344(%r12), %rdi
	callq putchar
	movq 352(%r12), %rdi
	callq putchar
	movq 360(%r12), %rdi
	callq putchar
	movq 368(%r12), %rdi
	callq putchar
	movq 376(%r12), %rdi
	callq putchar
	movq 384(%r12), %rdi
	callq putchar
	movq 392(%r12), %rdi
	callq putchar
	movq 400(%r12), %rdi
	callq putchar
	movq 408(%r12), %rdi
	callq putchar
	movq 416(%r12), %rdi
	callq putchar
	movq 424(%r12), %rdi
	callq putchar
	movq 432(%r12), %rdi
	callq putchar
	movq 440(%r12), %rdi
	callq putchar
	movq 448(%r12), %rdi
	callq putchar
	movq 456(%r12), %rdi
	callq putchar
	movq 464(%r12), %rdi
	callq putchar
	movq 472(%r12), %rdi
	callq putchar
	movq 480(%r12), %rdi
	callq putchar
	movq 488(%r12), %rdi
	callq putchar
	movq 496(%r12), %rdi
	callq putchar
	movq 504(%r12), %rdi
	callq putchar
	movq 512(%r12), %rdi
	callq putchar
	movq 520(%r12), %rdi
	callq putchar
	leaq 528(%r12), %rbx
	movq 528(%r12), %rdi
	callq putchar
.p2align 4
.Lbb272:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb274
	addq $-8, %rbx
	jmp .Lbb272
.Lbb274:
	movq %rbx, %r12
	movq 16(%r12), %rax
	addq $-1, %rax
	movq %rax, 16(%r12)
	movq 8(%r12), %rdi
	callq putchar
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 96(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 168(%r12), %rdi
	callq putchar
	movq 176(%r12), %rdi
	callq putchar
	movq 184(%r12), %rdi
	callq putchar
	movq 192(%r12), %rdi
	callq putchar
	movq 200(%r12), %rdi
	callq putchar
	movq 208(%r12), %rdi
	callq putchar
	movq 216(%r12), %rdi
	callq putchar
	movq 224(%r12), %rdi
	callq putchar
	movq 232(%r12), %rdi
	callq putchar
	movq 240(%r12), %rdi
	callq putchar
	movq 248(%r12), %rdi
	callq putchar
	leaq 256(%r12), %rbx
	movq 256(%r12), %rdi
	callq putchar
.p2align 4
.Lbb276:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb278
	addq $-8, %rbx
	jmp .Lbb276
.Lbb278:
	movq %rbx, %r12
	leaq 24(%r12), %rbx
	movq 24(%r12), %rax
	addq $-1, %rax
	movq %rax, 24(%r12)
	jmp .Lbb260
.Lbb280:
	addq $10, %rax
	movq %rax, (%rbx)
	movq -8(%rbx), %rax
	addq $10, %rax
	movq %rax, -8(%rbx)
	movq %rbx, %rax
	subq $16, %rax
	movq (%rax), %rcx
	addq $-1, %rcx
	movq %rcx, (%rax)
.p2align 4
.Lbb281:
	movq (%rax), %rcx
	cmpl $0, %ecx
	jz .Lbb283
	addq $8, %rax
	jmp .Lbb281
.Lbb283:
	leaq -8(%rax), %rbx
	movq -8(%rax), %rdi
	callq putchar
.p2align 4
.Lbb284:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb286
	addq $-8, %rbx
	jmp .Lbb284
.Lbb286:
	movq %rbx, %r12
	movq 8(%r12), %rdi
	callq putchar
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 96(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 168(%r12), %rdi
	callq putchar
	movq 176(%r12), %rdi
	callq putchar
	movq 184(%r12), %rdi
	callq putchar
	movq 192(%r12), %rdi
	callq putchar
	movq 200(%r12), %rdi
	callq putchar
	movq 208(%r12), %rdi
	callq putchar
	movq 216(%r12), %rdi
	callq putchar
	movq 224(%r12), %rdi
	callq putchar
	movq 232(%r12), %rdi
	callq putchar
	movq 240(%r12), %rdi
	callq putchar
	movq 248(%r12), %rdi
	callq putchar
	leaq 256(%r12), %rbx
	movq 256(%r12), %rdi
	callq putchar
.p2align 4
.Lbb288:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb290
	addq $-8, %rbx
	jmp .Lbb288
.Lbb290:
	leaq 32(%rbx), %rax
	movq 32(%rbx), %rcx
	addq $-1, %rcx
	movq %rcx, 32(%rbx)
	jmp .Lbb259
.Lbb291:
	addq $1, %rcx
	movq %rcx, (%rax)
	movq -8(%rax), %rcx
	addq $-2, %rcx
	movq %rcx, -8(%rax)
.p2align 4
.Lbb292:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb312
.p2align 4
.Lbb293:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb295
	addq $8, %rbx
	jmp .Lbb293
.Lbb295:
	movq %rbx, %r12
	addq $-16, %rbx
	movq -16(%r12), %rdi
	callq putchar
	movq -16(%r12), %rdi
	callq putchar
.p2align 4
.Lbb296:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb298
	addq $-8, %rbx
	jmp .Lbb296
.Lbb298:
	movq %rbx, %r12
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 96(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 168(%r12), %rdi
	callq putchar
	movq 176(%r12), %rdi
	callq putchar
	movq 184(%r12), %rdi
	callq putchar
	movq 192(%r12), %rdi
	callq putchar
	movq 200(%r12), %rdi
	callq putchar
	movq 208(%r12), %rdi
	callq putchar
	movq 216(%r12), %rdi
	callq putchar
	movq 224(%r12), %rdi
	callq putchar
	movq 232(%r12), %rdi
	callq putchar
	movq 240(%r12), %rdi
	callq putchar
	movq 248(%r12), %rdi
	callq putchar
	movq 256(%r12), %rdi
	callq putchar
	leaq 264(%r12), %rbx
	movq 264(%r12), %rdi
	callq putchar
.p2align 4
.Lbb300:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb302
	addq $-8, %rbx
	jmp .Lbb300
.Lbb302:
	movq %rbx, %r12
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 96(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 264(%r12), %rdi
	callq putchar
	movq 272(%r12), %rdi
	callq putchar
	movq 280(%r12), %rdi
	callq putchar
	movq 288(%r12), %rdi
	callq putchar
	movq 296(%r12), %rdi
	callq putchar
	movq 304(%r12), %rdi
	callq putchar
	movq 312(%r12), %rdi
	callq putchar
	movq 320(%r12), %rdi
	callq putchar
	movq 328(%r12), %rdi
	callq putchar
	movq 336(%r12), %rdi
	callq putchar
	movq 344(%r12), %rdi
	callq putchar
	movq 352(%r12), %rdi
	callq putchar
	movq 360(%r12), %rdi
	callq putchar
	movq 368(%r12), %rdi
	callq putchar
	movq 376(%r12), %rdi
	callq putchar
	movq 384(%r12), %rdi
	callq putchar
	movq 392(%r12), %rdi
	callq putchar
	movq 400(%r12), %rdi
	callq putchar
	movq 408(%r12), %rdi
	callq putchar
	movq 416(%r12), %rdi
	callq putchar
	movq 424(%r12), %rdi
	callq putchar
	movq 432(%r12), %rdi
	callq putchar
	movq 440(%r12), %rdi
	callq putchar
	movq 448(%r12), %rdi
	callq putchar
	movq 456(%r12), %rdi
	callq putchar
	movq 464(%r12), %rdi
	callq putchar
	movq 472(%r12), %rdi
	callq putchar
	movq 480(%r12), %rdi
	callq putchar
	movq 488(%r12), %rdi
	callq putchar
	movq 496(%r12), %rdi
	callq putchar
	movq 504(%r12), %rdi
	callq putchar
	movq 512(%r12), %rdi
	callq putchar
	movq 520(%r12), %rdi
	callq putchar
	leaq 528(%r12), %rbx
	movq 528(%r12), %rdi
	callq putchar
.p2align 4
.Lbb304:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb306
	addq $-8, %rbx
	jmp .Lbb304
.Lbb306:
	movq %rbx, %r12
	movq 16(%r12), %rax
	leaq -1(%rax), %rdi
	movq %rdi, 16(%r12)
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 96(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 168(%r12), %rdi
	callq putchar
	movq 176(%r12), %rdi
	callq putchar
	movq 184(%r12), %rdi
	callq putchar
	movq 192(%r12), %rdi
	callq putchar
	movq 200(%r12), %rdi
	callq putchar
	movq 208(%r12), %rdi
	callq putchar
	movq 216(%r12), %rdi
	callq putchar
	movq 224(%r12), %rdi
	callq putchar
	movq 232(%r12), %rdi
	callq putchar
	movq 240(%r12), %rdi
	callq putchar
	movq 248(%r12), %rdi
	callq putchar
	leaq 256(%r12), %rbx
	movq 256(%r12), %rdi
	callq putchar
.p2align 4
.Lbb308:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb310
	addq $-8, %rbx
	jmp .Lbb308
.Lbb310:
	movq %rbx, %r12
	leaq 24(%r12), %rbx
	movq 24(%r12), %rax
	addq $-1, %rax
	movq %rax, 24(%r12)
	jmp .Lbb292
.Lbb312:
	addq $1, %rax
	movq %rax, (%rbx)
.p2align 4
.Lbb313:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb315
	addq $8, %rbx
	jmp .Lbb313
.Lbb315:
	movq %rbx, %r12
	leaq -8(%r12), %rbx
	movq -8(%r12), %rdi
	callq putchar
.p2align 4
.Lbb317:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb319
	addq $-8, %rbx
	jmp .Lbb317
.Lbb319:
	movq %rbx, %r12
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 168(%r12), %rdi
	callq putchar
	movq 176(%r12), %rdi
	callq putchar
	movq 184(%r12), %rdi
	callq putchar
	movq 192(%r12), %rdi
	callq putchar
	movq 200(%r12), %rdi
	callq putchar
	movq 208(%r12), %rdi
	callq putchar
	movq 216(%r12), %rdi
	callq putchar
	leaq 224(%r12), %rbx
	movq 224(%r12), %rdi
	callq putchar
	movq 232(%r12), %rdi
	callq putchar
	movq 240(%r12), %rdi
	callq putchar
	movq 248(%r12), %rdi
	callq putchar
	movq 256(%r12), %rdi
	callq putchar
	movq 224(%r12), %rdi
	callq putchar
.p2align 4
.Lbb321:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb323
	addq $8, %rbx
	jmp .Lbb321
.Lbb323:
	movq %rbx, %r12
	leaq -16(%r12), %rbx
	movq -16(%r12), %rdi
	callq putchar
	movq -16(%r12), %rdi
	callq putchar
.p2align 4
.Lbb325:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb327
	addq $-8, %rbx
	jmp .Lbb325
.Lbb327:
	movq %rbx, %r12
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 168(%r12), %rdi
	callq putchar
	movq 176(%r12), %rdi
	callq putchar
	movq 184(%r12), %rdi
	callq putchar
	movq 192(%r12), %rdi
	callq putchar
	movq 200(%r12), %rdi
	callq putchar
	movq 208(%r12), %rdi
	callq putchar
	movq 216(%r12), %rdi
	callq putchar
	movq 224(%r12), %rdi
	callq putchar
	movq 232(%r12), %rdi
	callq putchar
	movq 240(%r12), %rdi
	callq putchar
	movq 248(%r12), %rdi
	callq putchar
	movq 256(%r12), %rdi
	callq putchar
	leaq 264(%r12), %rbx
	movq 264(%r12), %rdi
	callq putchar
.p2align 4
.Lbb329:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb331
	addq $-8, %rbx
	jmp .Lbb329
.Lbb331:
	movq %rbx, %r12
	movq 16(%r12), %rdi
	callq putchar
	movq 40(%r12), %rdi
	callq putchar
	movq 48(%r12), %rdi
	callq putchar
	movq 56(%r12), %rdi
	callq putchar
	movq 64(%r12), %rdi
	callq putchar
	movq 72(%r12), %rdi
	callq putchar
	movq 80(%r12), %rdi
	callq putchar
	movq 88(%r12), %rdi
	callq putchar
	movq 104(%r12), %rdi
	callq putchar
	movq 112(%r12), %rdi
	callq putchar
	movq 120(%r12), %rdi
	callq putchar
	movq 128(%r12), %rdi
	callq putchar
	movq 136(%r12), %rdi
	callq putchar
	movq 144(%r12), %rdi
	callq putchar
	movq 152(%r12), %rdi
	callq putchar
	movq 160(%r12), %rdi
	callq putchar
	movq 264(%r12), %rdi
	callq putchar
	movq 272(%r12), %rdi
	callq putchar
	movq 280(%r12), %rdi
	callq putchar
	movq 288(%r12), %rdi
	callq putchar
	movq 296(%r12), %rdi
	callq putchar
	movq 304(%r12), %rdi
	callq putchar
	movq 312(%r12), %rdi
	callq putchar
	movq 320(%r12), %rdi
	callq putchar
	movq 328(%r12), %rdi
	callq putchar
	movq 336(%r12), %rdi
	callq putchar
	movq 344(%r12), %rdi
	callq putchar
	movq 352(%r12), %rdi
	callq putchar
	movq 360(%r12), %rdi
	callq putchar
	movq 368(%r12), %rdi
	callq putchar
	movq 376(%r12), %rdi
	callq putchar
	movq 384(%r12), %rdi
	callq putchar
	movq 392(%r12), %rdi
	callq putchar
	movq 400(%r12), %rdi
	callq putchar
	movq 408(%r12), %rdi
	callq putchar
	movq 416(%r12), %rdi
	callq putchar
	movq 424(%r12), %rdi
	callq putchar
	movq 432(%r12), %rdi
	callq putchar
	movq 440(%r12), %rdi
	callq putchar
	movq 448(%r12), %rdi
	callq putchar
	movq 456(%r12), %rdi
	callq putchar
	movq 464(%r12), %rdi
	callq putchar
	movq 472(%r12), %rdi
	callq putchar
	movq 480(%r12), %rdi
	callq putchar
	movq 488(%r12), %rdi
	callq putchar
	movq 496(%r12), %rdi
	callq putchar
	movq 504(%r12), %rdi
	callq putchar
	movq 512(%r12), %rdi
	callq putchar
	movq 520(%r12), %rdi
	callq putchar
	leaq 528(%r12), %rbx
	movq 528(%r12), %rdi
	callq putchar
.p2align 4
.Lbb333:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb335
	addq $8, %rbx
	jmp .Lbb333
.Lbb335:
	movq %rbx, %rax
	subq $32, %rax
	movq (%rax), %rdi
	callq putchar
	movq %rbx, %rax
	subq $48, %rax
	movq (%rax), %rdi
	callq putchar
	subq $72, %rbx
	movq (%rbx), %rdi
	callq putchar
.p2align 4
.Lbb336:
	movq (%rbx), %rax
	cmpl $0, %eax
	jz .Lbb338
	addq $-8, %rbx
	jmp .Lbb336
.Lbb338:
	movq 40(%rbx), %rdi
	callq putchar
	movq 48(%rbx), %rdi
	callq putchar
	movq 56(%rbx), %rdi
	callq putchar
	movq 64(%rbx), %rdi
	callq putchar
	movq 72(%rbx), %rdi
	callq putchar
	movq 80(%rbx), %rdi
	callq putchar
	movq 88(%rbx), %rdi
	callq putchar
	movq 96(%rbx), %rdi
	callq putchar
	movq 104(%rbx), %rdi
	callq putchar
	movq 112(%rbx), %rdi
	callq putchar
	movq 120(%rbx), %rdi
	callq putchar
	movq 128(%rbx), %rdi
	callq putchar
	movq 136(%rbx), %rdi
	callq putchar
	movq 144(%rbx), %rdi
	callq putchar
	movq 152(%rbx), %rdi
	callq putchar
	movq 160(%rbx), %rdi
	callq putchar
	movq 168(%rbx), %rdi
	callq putchar
	movq 176(%rbx), %rdi
	callq putchar
	movq 184(%rbx), %rdi
	callq putchar
	movq 192(%rbx), %rdi
	callq putchar
	movq 200(%rbx), %rdi
	callq putchar
	movq 208(%rbx), %rdi
	callq putchar
	movq 216(%rbx), %rdi
	callq putchar
	movq 224(%rbx), %rdi
	callq putchar
	movq 232(%rbx), %rdi
	callq putchar
	movq 240(%rbx), %rdi
	callq putchar
	movq 248(%rbx), %rdi
	callq putchar
	movq 256(%rbx), %rdi
	callq putchar
	movq 264(%rbx), %rdi
	callq putchar
	movl $0, %eax
	popq %r12
	popq %rbx
	leave
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
