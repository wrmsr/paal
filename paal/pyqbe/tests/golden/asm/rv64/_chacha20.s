.text
.balign 16
.globl chacha20_rounds_qbe
chacha20_rounds_qbe:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -64
	sd s1, 0(sp)
	sd s2, 8(sp)
	sd s3, 16(sp)
	sd s4, 24(sp)
	sd s5, 32(sp)
	mv t1, a1
	lw t0, 0(t1)
	add t2, t1, 4
	lw t3, 0(t2)
	add t2, t1, 8
	lw a1, 0(t2)
	add t2, t1, 12
	lw a4, 0(t2)
	add t2, t1, 16
	lw s4, 0(t2)
	add t2, t1, 20
	lw s1, 0(t2)
	add t2, t1, 24
	lw s2, 0(t2)
	add t2, t1, 28
	lw s3, 0(t2)
	add t2, t1, 32
	lw a3, 0(t2)
	add t2, t1, 36
	lw a6, 0(t2)
	add t2, t1, 40
	lw t2, 0(t2)
	add t4, t1, 44
	lw t5, 0(t4)
	add t4, t1, 48
	lw t4, 0(t4)
	add a2, t1, 52
	lw a2, 0(a2)
	add a5, t1, 56
	lw a5, 0(a5)
	add t1, t1, 60
	lw t1, 0(t1)
	li a7, 10
.L1:
	addw t0, s4, t0
	xor s5, t4, t0
	sllw t4, s5, 16
	srlw s5, s5, 16
	xor t4, t4, s5
	addw a3, a3, t4
	xor s5, s4, a3
	sllw s4, s5, 12
	srlw s5, s5, 20
	xor s4, s4, s5
	addw t0, t0, s4
	xor s5, t4, t0
	sllw t4, s5, 8
	srlw s5, s5, 24
	xor t4, t4, s5
	addw a3, a3, t4
	xor s5, s4, a3
	sllw s4, s5, 7
	srlw s5, s5, 25
	xor s4, s4, s5
	addw t3, s1, t3
	xor s5, a2, t3
	sllw a2, s5, 16
	srlw s5, s5, 16
	xor a2, a2, s5
	addw a6, a6, a2
	xor s5, s1, a6
	sllw s1, s5, 12
	srlw s5, s5, 20
	xor s1, s1, s5
	addw t3, t3, s1
	xor s5, a2, t3
	sllw a2, s5, 8
	srlw s5, s5, 24
	xor a2, a2, s5
	addw a6, a6, a2
	xor s5, s1, a6
	sllw s1, s5, 7
	srlw s5, s5, 25
	xor s1, s1, s5
	addw a1, s2, a1
	xor s5, a5, a1
	sllw a5, s5, 16
	srlw s5, s5, 16
	xor a5, a5, s5
	addw t2, t2, a5
	xor s5, s2, t2
	sllw s2, s5, 12
	srlw s5, s5, 20
	xor s2, s2, s5
	addw a1, a1, s2
	xor s5, a5, a1
	sllw a5, s5, 8
	srlw s5, s5, 24
	xor a5, a5, s5
	addw t2, t2, a5
	xor s5, s2, t2
	sllw s2, s5, 7
	srlw s5, s5, 25
	xor s2, s2, s5
	addw a4, s3, a4
	xor s5, t1, a4
	sllw t1, s5, 16
	srlw s5, s5, 16
	xor t1, t1, s5
	addw t5, t5, t1
	xor s5, s3, t5
	sllw s3, s5, 12
	srlw s5, s5, 20
	xor s3, s3, s5
	addw a4, a4, s3
	xor s5, t1, a4
	sllw t1, s5, 8
	srlw s5, s5, 24
	xor t1, t1, s5
	addw t5, t5, t1
	xor s5, s3, t5
	sllw s3, s5, 7
	srlw s5, s5, 25
	xor s3, s3, s5
	addw t0, t0, s1
	xor s5, t1, t0
	sllw t1, s5, 16
	srlw s5, s5, 16
	xor t1, t1, s5
	addw t2, t2, t1
	xor s5, s1, t2
	sllw s1, s5, 12
	srlw s5, s5, 20
	xor s1, s1, s5
	addw t0, t0, s1
	xor s5, t1, t0
	sllw t1, s5, 8
	srlw s5, s5, 24
	xor t1, t1, s5
	addw t2, t2, t1
	xor s5, s1, t2
	sllw s1, s5, 7
	srlw s5, s5, 25
	xor s1, s1, s5
	addw t3, t3, s2
	xor s5, t4, t3
	sllw t4, s5, 16
	srlw s5, s5, 16
	xor t4, t4, s5
	addw t5, t5, t4
	xor s5, s2, t5
	sllw s2, s5, 12
	srlw s5, s5, 20
	xor s2, s2, s5
	addw t3, t3, s2
	xor s5, t4, t3
	sllw t4, s5, 8
	srlw s5, s5, 24
	xor t4, t4, s5
	addw t5, t5, t4
	xor s5, s2, t5
	sllw s2, s5, 7
	srlw s5, s5, 25
	xor s2, s2, s5
	addw a1, a1, s3
	xor s5, a2, a1
	sllw a2, s5, 16
	srlw s5, s5, 16
	xor a2, a2, s5
	addw a3, a3, a2
	xor s5, s3, a3
	sllw s3, s5, 12
	srlw s5, s5, 20
	xor s3, s3, s5
	addw a1, a1, s3
	xor s5, a2, a1
	sllw a2, s5, 8
	srlw s5, s5, 24
	xor a2, a2, s5
	addw a3, a3, a2
	xor s5, s3, a3
	sllw s3, s5, 7
	srlw s5, s5, 25
	xor s3, s3, s5
	addw a4, s4, a4
	xor s5, a5, a4
	sllw a5, s5, 16
	srlw s5, s5, 16
	xor a5, a5, s5
	addw a6, a6, a5
	xor s5, s4, a6
	sllw s4, s5, 12
	srlw s5, s5, 20
	xor s4, s4, s5
	addw a4, a4, s4
	xor s5, a5, a4
	sllw a5, s5, 8
	srlw s5, s5, 24
	xor a5, a5, s5
	addw a6, a6, a5
	xor s5, s4, a6
	sllw s4, s5, 7
	srlw s5, s5, 25
	xor s4, s4, s5
	li s5, 10
	subw a7, a7, s5
	bnez a7, .L1
	sw t0, 0(a0)
	add t0, a0, 4
	sw t3, 0(t0)
	add t0, a0, 8
	sw a1, 0(t0)
	add t0, a0, 12
	sw a4, 0(t0)
	add t0, a0, 16
	sw s4, 0(t0)
	add t0, a0, 20
	sw s1, 0(t0)
	add t0, a0, 24
	sw s2, 0(t0)
	add t0, a0, 28
	sw s3, 0(t0)
	add t0, a0, 32
	sw a3, 0(t0)
	add t0, a0, 36
	sw a6, 0(t0)
	add t0, a0, 40
	sw t2, 0(t0)
	add t0, a0, 44
	sw t5, 0(t0)
	add t0, a0, 48
	sw t4, 0(t0)
	add t0, a0, 52
	sw a2, 0(t0)
	add t0, a0, 56
	sw a5, 0(t0)
	add t0, a0, 60
	sw t1, 0(t0)
	ld s1, 0(sp)
	ld s2, 8(sp)
	ld s3, 16(sp)
	ld s4, 24(sp)
	ld s5, 32(sp)
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type chacha20_rounds_qbe, @function
.size chacha20_rounds_qbe, .-chacha20_rounds_qbe
/* end function chacha20_rounds_qbe */

.section .note.GNU-stack,"",@progbits
